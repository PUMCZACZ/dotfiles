#!/usr/bin/env python3
"""Serve brief.html on localhost and wait for the owner's answers.

The page's "Wyślij do agenta" button POSTs the answers here. The server then
1. writes answers.json and answers.md next to brief.html,
2. prints the answers (Markdown) to stdout and exits 0, so an agent waiting on this
   command (Claude Code background task, Antigravity/Codex long-running command) wakes up,
3. with --push, also types a one-line pointer into the agent's terminal pane (Rex or tmux),
   which resumes an agent whose turn has already ended.

Only 127.0.0.1 is bound; every request needs the random token from the URL.
Exit codes: 0 answers received, 2 timeout, 1 error.
"""

import argparse
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

SKILL_DIR = Path(__file__).resolve().parent.parent
MERMAID = SKILL_DIR / "brief" / "vendor" / "mermaid.min.js"
MAX_BODY = 1024 * 1024
STATE_FILE = "brief.server.json"


class State:
    def __init__(self, tdir: Path, spec_id: str, token: str, agent: str) -> None:
        self.tdir = tdir
        self.spec_id = spec_id
        self.token = token
        self.agent = agent
        self.done = threading.Event()
        self.markdown = ""
        self.answers_md: Optional[Path] = None
        self.lock = threading.Lock()


def make_handler(state: State):
    class Handler(BaseHTTPRequestHandler):
        server_version = "spec-flow-brief/1"

        def log_message(self, fmt: str, *args: Any) -> None:  # keep stdout for the answers
            return

        def _authorized(self) -> bool:
            query = parse_qs(urlparse(self.path).query)
            return secrets.compare_digest(query.get("token", [""])[0], state.token)

        def _send(self, code: int, body: bytes, ctype: str, extra: Optional[Dict[str, str]] = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, val in (extra or {}).items():
                self.send_header(key, val)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code: int, payload: Dict[str, Any]) -> None:
            self._send(code, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path in ("/", "/brief.html"):
                if not self._authorized():
                    return self._send(403, b"Missing or wrong token. Open the URL printed by brief_wait.", "text/plain; charset=utf-8")
                brief = state.tdir / "brief.html"
                if not brief.is_file():
                    return self._send(404, b"brief.html not rendered yet", "text/plain; charset=utf-8")
                return self._send(200, brief.read_bytes(), "text/html; charset=utf-8")
            if path == "/_status":
                if not self._authorized():
                    return self._json(403, {"error": "token"})
                return self._json(200, {"waiting": not state.done.is_set(), "id": state.spec_id, "agent": state.agent})
            if path == "/_assets/mermaid.min.js":
                if not MERMAID.is_file():
                    return self._send(404, b"", "text/javascript")
                return self._send(
                    200, MERMAID.read_bytes(), "text/javascript; charset=utf-8", {"Cache-Control": "max-age=86400"}
                )
            return self._send(404, b"not found", "text/plain; charset=utf-8")

        do_HEAD = do_GET

        def do_POST(self) -> None:  # noqa: N802
            if urlparse(self.path).path != "/answers":
                return self._json(404, {"error": "not found"})
            if not self._authorized():
                return self._json(403, {"error": "Zły token — otwórz brief z linku od agenta."})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length <= 0 or length > MAX_BODY:
                return self._json(400, {"error": "Pusta albo za duża odpowiedź."})
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                markdown = str(payload["markdown"]).strip()
                answers = payload.get("answers", {})
            except Exception:
                return self._json(400, {"error": "Niepoprawny JSON."})
            with state.lock:
                if state.done.is_set():
                    return self._json(409, {"error": "Odpowiedzi zostały już wysłane."})
                state.answers_md = write_answers(state.tdir, answers, markdown)
                state.markdown = markdown
                state.done.set()
            return self._json(200, {"ok": True, "message": "Agent dostał odpowiedzi i kontynuuje. Możesz zamknąć kartę."})

    return Handler


def write_answers(tdir: Path, answers: Any, markdown: str) -> Path:
    received = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    (tdir / "answers.json").write_text(
        json.dumps({"receivedAt": received, "answers": answers}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    md_path = tdir / "answers.md"
    md_path.write_text(f"<!-- received {received} from brief.html -->\n{markdown}\n", encoding="utf-8")
    return md_path


def stop_previous(tdir: Path) -> None:
    """A re-rendered brief replaces the server still waiting on the old one."""
    state_path = tdir / STATE_FILE
    try:
        pid = int(json.loads(state_path.read_text(encoding="utf-8")).get("pid", 0))
    except Exception:
        return
    if pid <= 0 or pid == os.getpid():
        return
    try:
        cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    except Exception:
        return
    if "brief_server.py" in cmd:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def push_line(mode: str, text: str) -> str:
    """Type `text` + Enter into the agent's terminal pane. Returns the channel used or ''."""
    if mode == "auto":
        if os.environ.get("REX_BLOCK") and shutil.which("rex"):
            mode = "rex"
        elif os.environ.get("TMUX_PANE") and shutil.which("tmux"):
            mode = "tmux"
        else:
            return ""
    try:
        if mode == "rex":
            block = os.environ.get("REX_BLOCK", "")
            target = ["-b", block] if block else []
            subprocess.run(["rex", "send", *target, text], check=True, capture_output=True, timeout=15)
            time.sleep(0.3)
            subprocess.run(["rex", "send-key", *target, "enter"], check=True, capture_output=True, timeout=15)
            return "rex"
        if mode == "tmux":
            pane = os.environ.get("TMUX_PANE", "")
            target = ["-t", pane] if pane else []
            subprocess.run(["tmux", "send-keys", *target, "-l", text], check=True, capture_output=True, timeout=15)
            time.sleep(0.3)
            subprocess.run(["tmux", "send-keys", *target, "Enter"], check=True, capture_output=True, timeout=15)
            return "tmux"
    except Exception as exc:
        print(f"brief_wait: push via {mode} failed: {exc}", file=sys.stderr)
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve brief.html and wait for the owner's answers")
    parser.add_argument("--dir", required=True, help="Ticket directory holding brief.html")
    parser.add_argument("--id", default="", help="Spec ID (for messages)")
    parser.add_argument("--port", type=int, default=0, help="Port (0 = random)")
    parser.add_argument("--timeout", type=int, default=4 * 3600, help="Seconds to wait (0 = forever)")
    parser.add_argument("--open", dest="open_browser", action="store_true", help="Open the brief in the browser")
    parser.add_argument("--push", choices=["none", "auto", "rex", "tmux"], default="none",
                        help="Also type a pointer to the answers into the agent's terminal pane")
    parser.add_argument("--agent", default="", help="Label of the waiting agent, shown on the send button")
    parser.add_argument("--url-file", default="", help="Write the brief URL to this file")
    args = parser.parse_args()

    tdir = Path(args.dir).resolve()
    if not (tdir / "brief.html").is_file():
        print(f"brief_wait: {tdir}/brief.html missing; run render_brief first", file=sys.stderr)
        return 1
    spec_id = args.id or tdir.name.split("-", 2)[0]

    stop_previous(tdir)
    state = State(tdir, spec_id, secrets.token_urlsafe(18), args.agent)
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(state))
    except OSError as exc:
        print(f"brief_wait: cannot listen on 127.0.0.1:{args.port}: {exc}", file=sys.stderr)
        return 1
    httpd.daemon_threads = True
    port = httpd.server_address[1]
    url = f"http://127.0.0.1:{port}/brief.html?token={state.token}"
    state_path = tdir / STATE_FILE
    state_path.write_text(json.dumps({"pid": os.getpid(), "url": url, "port": port}) + "\n", encoding="utf-8")
    if args.url_file:
        Path(args.url_file).write_text(url + "\n", encoding="utf-8")

    def cleanup(*_: Any) -> None:
        try:
            if json.loads(state_path.read_text(encoding="utf-8")).get("pid") == os.getpid():
                state_path.unlink()
        except Exception:
            pass

    def on_term(*_: Any) -> None:
        cleanup()
        os._exit(3)

    signal.signal(signal.SIGTERM, on_term)

    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    print(f"BRIEF_URL={url}", file=sys.stderr, flush=True)
    if args.open_browser:
        opener = shutil.which("open") or shutil.which("xdg-open")
        try:
            if opener:
                subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                webbrowser.open(url)
        except Exception:
            pass

    got = state.done.wait(args.timeout if args.timeout > 0 else None)
    time.sleep(0.4)  # let the browser receive the 200 before the socket closes
    httpd.shutdown()
    cleanup()
    if not got:
        print(f"brief_wait: no answers after {args.timeout}s; the brief is still at {tdir / 'brief.html'}", file=sys.stderr)
        return 2

    print(state.markdown)
    print(f"\nANSWERS_FILE={state.answers_md}")
    sys.stdout.flush()
    if args.push != "none":
        line = (
            f"Odpowiedzi z brief.html dla {spec_id} są w {state.answers_md} — "
            f"wczytaj je i kontynuuj /spec {spec_id}."
        )
        channel = push_line(args.push, line)
        if channel:
            print(f"PUSHED_VIA={channel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
