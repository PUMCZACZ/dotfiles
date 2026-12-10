#!/usr/bin/env python3
"""Render brief.json into a self-contained, interactive brief.html.

The page is built from the template in <skill>/brief/ (index.html, brief.css, brief.js);
a repo can override any of the three files in .spec-flow/brief/ (--template-dir).
Mermaid diagrams (flow.diagram, diagrams[]) are drawn in the browser by mermaid.min.js,
loaded from the local server, the vendored copy, or the CDN, in that order.

Text limits keep the brief short: every overrun is printed to stderr as a lint warning
(--strict turns them into an error). The agent fixes the JSON, never the HTML.
"""

import argparse
import hashlib
import html
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE_DIR = SKILL_DIR / "brief"
MERMAID_VERSION = "12.4.1"
MERMAID_CDN = f"https://cdn.jsdelivr.net/npm/mermaid@{MERMAID_VERSION}/dist/mermaid.min.js"
TEMPLATE_FILES = ("index.html", "brief.css", "brief.js")

# (path pattern, max characters). Lists: max items.
TEXT_LIMITS = {
    "title": 80,
    "northStar.purpose": 220,
    "northStar.done[]": 140,
    "northStar.outOfScope[]": 120,
    "flow.before[].label": 60,
    "flow.before[].detail": 110,
    "flow.after[].label": 60,
    "flow.after[].detail": 110,
    "codeShape[].responsibility": 140,
    "constraints[]": 160,
    "decisions[].title": 90,
    "decisions[].problem": 240,
    "decisions[].example": 200,
    "decisions[].options[].label": 80,
    "decisions[].options[].benefit": 120,
    "decisions[].options[].cost": 120,
    "assumptions[].assumption": 140,
    "assumptions[].reason": 120,
    "diagrams[].caption": 140,
}
LIST_LIMITS = {
    "northStar.done": 4,
    "northStar.outOfScope": 4,
    "flow.before": 6,
    "flow.after": 6,
    "constraints": 6,
    "decisions": 5,
    "assumptions": 8,
    "diagrams": 3,
}
MERMAID_MAX_LINES = 40


def esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def as_list(val: Any) -> List[Any]:
    if val is None:
        return []
    return val if isinstance(val, list) else [val]


# --------------------------------------------------------------------------- lint


def lint(data: Dict[str, Any]) -> List[str]:
    """Return human-readable warnings for text that is too long or lists that are too big."""
    warnings: List[str] = []

    def walk(node: Any, parts: List[str], shown: str) -> None:
        if not parts:
            if isinstance(node, str):
                key_pattern = shown_pattern(shown)
                limit = TEXT_LIMITS.get(key_pattern)
                if limit and len(node) > limit:
                    warnings.append(f"{shown}: {len(node)} znaków (limit {limit}) — skróć albo przenieś do diagramu")
            return
        head, rest = parts[0], parts[1:]
        if head.endswith("[]"):
            name = head[:-2]
            items = node.get(name) if isinstance(node, dict) else None
            for idx, item in enumerate(as_list(items)):
                walk(item, rest, f"{shown + '.' if shown else ''}{name}[{idx}]")
        elif isinstance(node, dict) and head in node:
            walk(node[head], rest, f"{shown + '.' if shown else ''}{head}")

    for pattern in TEXT_LIMITS:
        walk(data, pattern.split("."), "")

    for pattern, max_items in LIST_LIMITS.items():
        node: Any = data
        for part in pattern.split("."):
            node = node.get(part) if isinstance(node, dict) else None
        count = len(as_list(node))
        if count > max_items:
            warnings.append(f"{pattern}: {count} pozycji (limit {max_items}) — zostaw najważniejsze")

    for idx, dec in enumerate(as_list(data.get("decisions"))):
        n = len(as_list(dec.get("options") if isinstance(dec, dict) else None))
        if n and not 2 <= n <= 3:
            warnings.append(f"decisions[{idx}].options: {n} opcji (oczekiwane 2–3)")

    for label, src in collect_mermaid_sources(data):
        lines = [ln for ln in src.splitlines() if ln.strip()]
        if len(lines) > MERMAID_MAX_LINES:
            warnings.append(f"{label}: {len(lines)} linii Mermaid (limit {MERMAID_MAX_LINES}) — podziel na mniejsze diagramy")
    return warnings


def shown_pattern(shown: str) -> str:
    return re.sub(r"\[\d+\]", "[]", shown)


def collect_mermaid_sources(data: Dict[str, Any]) -> List[Tuple[str, str]]:
    out = []
    flow = data.get("flow") if isinstance(data.get("flow"), dict) else {}
    if isinstance(flow.get("diagram"), str) and flow["diagram"].strip():
        out.append(("flow.diagram", flow["diagram"]))
    for idx, diag in enumerate(as_list(data.get("diagrams"))):
        src = diag.get("mermaid") if isinstance(diag, dict) else diag
        if isinstance(src, str) and src.strip():
            out.append((f"diagrams[{idx}].mermaid", src))
    return out


# ----------------------------------------------------------------------- sections


def render_marks(items: List[Any], cls: str, empty: str) -> str:
    if not items:
        return f'<ul class="marks {cls}"><li class="empty">{esc(empty)}</li></ul>'
    return f'<ul class="marks {cls}">' + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"


def render_steps(steps: List[Any]) -> str:
    if not steps:
        return '<p class="step-detail">Nie opisano.</p>'
    rows = []
    for step in steps:
        if isinstance(step, dict):
            label = step.get("label") or step.get("title") or ""
            detail = step.get("detail", "")
        else:
            label, detail = str(step), ""
        detail_html = f'<div class="step-detail">{esc(detail)}</div>' if detail else ""
        rows.append(f'<li><div class="step-label">{esc(label)}</div>{detail_html}</li>')
    return '<ol class="steps">' + "".join(rows) + "</ol>"


def render_diagram(src: str, title: str = "", caption: str = "") -> str:
    head = ""
    if title or caption:
        head = (
            "<figcaption>"
            + (f"<strong>{esc(title)}</strong>" if title else "")
            + (f"<span>{esc(caption)}</span>" if caption else "")
            + "</figcaption>"
        )
    # Mermaid reads textContent, so the source is HTML-escaped and never executed as markup.
    return (
        f'<figure class="diagram">{head}'
        f'<div class="diagram-canvas is-loading"></div>'
        f'<pre class="mermaid-src" hidden>{esc(src.strip())}</pre>'
        "</figure>"
    )


def render_code_shape(shape: List[Dict[str, Any]]) -> str:
    if not shape:
        return '<div class="empty-state">Bez zmian w strukturze klas (np. drobny fix).</div>'
    rows = []
    prev_step = None
    for idx, item in enumerate(shape):
        if not isinstance(item, dict):
            item = {"responsibility": str(item)}
        step = item.get("step", idx + 1)
        path = item.get("path", "")
        name = item.get("symbol") or item.get("name") or (Path(path).name if path else f"Element {idx + 1}")
        action = str(item.get("action", "create")).lower()
        tag_cls = {"create": "tag-create", "modify": "tag-modify", "delete": "tag-delete"}.get(action, "")
        action_label = {"create": "nowy", "modify": "zmiana", "delete": "usunięcie"}.get(action, action)
        step_cell = esc(step) if step != prev_step else ""
        row_cls = ' class="step-start"' if step != prev_step and idx else ""
        prev_step = step
        path_html = f'<span class="path">{esc(path)}</span>' if path else ""
        rows.append(
            f"<tr{row_cls}>"
            f'<td class="col-step">{step_cell}</td>'
            f'<td><span class="tag {tag_cls}">{esc(action_label)}</span><span class="symbol">{esc(name)}</span>{path_html}</td>'
            f'<td>{esc(item.get("responsibility", ""))}</td>'
            "</tr>"
        )
    return (
        '<table class="shape"><thead><tr><th class="col-step">Krok</th><th>Element</th>'
        "<th>Jedna odpowiedzialność</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
    )


def render_decisions(decisions: List[Dict[str, Any]]) -> str:
    if not decisions:
        return '<div class="empty-state">Brak otwartych decyzji — możesz od razu zatwierdzić plan.</div>'
    blocks = []
    for idx, dec in enumerate(decisions):
        did = str(dec.get("id") or f"D{idx + 1}")
        title = dec.get("title") or dec.get("question") or f"Decyzja {did}"
        problem = dec.get("problem", "")
        example = dec.get("example", "")
        options = as_list(dec.get("options"))

        opts = []
        for oidx, opt in enumerate(options):
            if not isinstance(opt, dict):
                opt = {"label": str(opt)}
            key = str(opt.get("key") or chr(65 + oidx))
            label = opt.get("label", "")
            rec = bool(opt.get("recommended"))
            rec_html = '<span class="option-rec">rekomendowane</span>' if rec else ""
            tradeoffs = ""
            if opt.get("benefit") or opt.get("cost"):
                tradeoffs = '<dl class="option-tradeoffs">'
                if opt.get("benefit"):
                    tradeoffs += f'<dt class="pro">Plus</dt><dd>{esc(opt["benefit"])}</dd>'
                if opt.get("cost"):
                    tradeoffs += f'<dt class="con">Koszt</dt><dd>{esc(opt["cost"])}</dd>'
                tradeoffs += "</dl>"
            opts.append(
                f'<label class="option">'
                f'<input type="radio" name="decision-{esc(did)}" value="{esc(key)}" data-label="{esc(label)}"'
                f'{" data-recommended checked" if rec else ""}>'
                f'<span class="option-key">{esc(key)}</span>'
                f'<span class="option-body"><span class="option-label">{esc(label)}</span>'
                f"{rec_html}{tradeoffs}</span>"
                "</label>"
            )
        note_id = f"note-{did}"
        blocks.append(
            f'<article class="decision" data-id="{esc(did)}" data-title="{esc(title)}">'
            f'<div class="decision-head"><span class="decision-id">{esc(did)}</span><h3>{esc(title)}</h3></div>'
            + (f'<p class="decision-problem">{esc(problem)}</p>' if problem else "")
            + (f'<p class="decision-example">{esc(example)}</p>' if example else "")
            + f'<div class="options" role="radiogroup" aria-label="{esc(title)}">{"".join(opts)}</div>'
            f'<button type="button" class="note-toggle" aria-expanded="false" aria-controls="{esc(note_id)}">+ Dodaj uwagę</button>'
            f'<textarea class="decision-note" id="{esc(note_id)}" rows="2" hidden '
            f'placeholder="Np. A, ale logi trzymaj w osobnej tabeli"></textarea>'
            "</article>"
        )
    return "".join(blocks)


def render_constraints(constraints: List[Any]) -> str:
    items = "".join(f"<li>{esc(c)}</li>" for c in constraints)
    return (
        '<details class="fold"><summary>Fakty z kodu i ograniczenia'
        f'<span class="hint">{len(constraints)}</span></summary>'
        f'<div class="fold-body"><ul class="facts">{items}</ul></div></details>'
    )


def render_assumptions(assumptions: List[Any]) -> str:
    rows = []
    for idx, item in enumerate(assumptions):
        if isinstance(item, dict):
            aid = str(item.get("id") or f"A{idx + 1}")
            text = item.get("assumption") or item.get("text") or ""
            reason = item.get("reason", "")
        else:
            aid, text, reason = f"A{idx + 1}", str(item), ""
        why = f'<div class="assumption-why">{esc(reason)}</div>' if reason else ""
        rows.append(
            f'<div class="assumption" data-id="{esc(aid)}" data-text="{esc(text)}">'
            f'<span class="assumption-id">{esc(aid)}</span>'
            f'<div><div class="assumption-text">{esc(text)}</div>{why}</div>'
            f'<label class="assumption-change"><input type="checkbox" class="assumption-toggle">zmień</label>'
            f'<input type="text" class="assumption-note" hidden placeholder="Jak ma być zamiast tego?">'
            "</div>"
        )
    return (
        '<details class="fold"><summary>Domyślne założenia'
        f'<span class="hint">{len(assumptions)} · przyjęte bez pytania, rozwiń aby zmienić</span></summary>'
        f'<div class="fold-body">{"".join(rows)}</div></details>'
    )


# --------------------------------------------------------------------------- page


def build_sections(data: Dict[str, Any]) -> Tuple[str, List[Tuple[str, str, Optional[int]]]]:
    """Return (content html, toc entries (anchor, label, badge))."""
    spec_id = data.get("id", "SPEC")
    title = data.get("title", "Bez tytułu")
    north = data.get("northStar") if isinstance(data.get("northStar"), dict) else {}
    purpose = north.get("purpose") or data.get("summary", "")
    flow = data.get("flow") if isinstance(data.get("flow"), dict) else {}
    before, after = as_list(flow.get("before")), as_list(flow.get("after"))
    flow_diagram = flow.get("diagram") if isinstance(flow.get("diagram"), str) else ""
    diagrams = [d for d in as_list(data.get("diagrams")) if d]
    code_shape = as_list(data.get("codeShape"))
    decisions = [d for d in as_list(data.get("decisions")) if isinstance(d, dict)]
    assumptions = as_list(data.get("assumptions"))
    constraints = as_list(data.get("constraints"))

    toc: List[Tuple[str, str, Optional[int]]] = [("cel", "Cel", None)]
    parts: List[str] = []
    num = 0

    def section(anchor: str, label: str, body: str, count: str = "", note: str = "", badge: Optional[int] = None) -> None:
        nonlocal num
        num += 1
        toc.append((anchor, label, badge))
        count_html = f'<span class="count">{esc(count)}</span>' if count else ""
        note_html = f'<p class="section-note">{esc(note)}</p>' if note else ""
        parts.append(
            f'<section class="section" id="{anchor}">'
            f'<div class="section-head"><span class="section-num">{num:02d}</span><h2>{esc(label)}</h2>{count_html}</div>'
            f"{note_html}{body}</section>"
        )

    meta_bits = [
        f'<span class="spec-id">{esc(spec_id)}</span>',
        f'<span class="dot">poziom {esc(data.get("level", "medium"))}</span>',
        f'<span class="dot">rygor {esc(data.get("rigor", "pragmatic"))}</span>',
    ]
    masthead = (
        '<header class="masthead" id="cel">'
        f'<div class="eyebrow">{"".join(meta_bits)}<span class="spacer"></span>'
        '<button type="button" class="theme-toggle" id="themeToggle">Motyw</button></div>'
        f"<h1>{esc(title)}</h1>"
        + (f'<p class="lead">{esc(purpose)}</p>' if purpose else "")
        + '<div class="anchor-grid">'
        f'<div class="anchor-box"><h3>Gotowe, gdy</h3>{render_marks(as_list(north.get("done")), "done", "Do ustalenia")}</div>'
        f'<div class="anchor-box"><h3>Poza zakresem</h3>{render_marks(as_list(north.get("outOfScope")), "out", "Brak wykluczeń")}</div>'
        "</div></header>"
    )

    if before or after or flow_diagram:
        body = render_diagram(flow_diagram, "Docelowy przepływ") if flow_diagram else ""
        if before or after:
            body += (
                '<div class="flow-grid">'
                f'<div class="flow-col before"><h3>Teraz</h3>{render_steps(before)}</div>'
                f'<div class="flow-col after"><h3>Po zmianie</h3>{render_steps(after)}</div>'
                "</div>"
            )
        section("przeplyw", "Jak to działa", body)

    if diagrams:
        body = ""
        for diag in diagrams:
            if isinstance(diag, dict):
                body += render_diagram(diag.get("mermaid", ""), diag.get("title", ""), diag.get("caption", ""))
            else:
                body += render_diagram(str(diag))
        section("diagramy", "Diagramy", body)

    section(
        "ksztalt",
        "Kształt kodu",
        render_code_shape(code_shape),
        count=f"{len(code_shape)} elem." if code_shape else "",
    )

    decisions_body = render_decisions(decisions) + (
        '<div class="general-note"><label for="generalNote">Coś jeszcze?</label>'
        '<span class="hint">Opcjonalnie: uwaga do całego planu.</span>'
        '<textarea id="generalNote" rows="2" placeholder="Np. zacznij od kroku 2"></textarea></div>'
    )
    section(
        "decyzje",
        "Decyzje",
        decisions_body,
        count=f"{len(decisions)} do wyboru" if decisions else "",
        note="Rekomendacje są już zaznaczone — zmień tylko to, z czym się nie zgadzasz." if decisions else "",
        badge=len(decisions) or None,
    )

    if constraints or assumptions:
        body = (render_constraints(constraints) if constraints else "") + (
            render_assumptions(assumptions) if assumptions else ""
        )
        section("kontekst", "Kontekst i założenia", body)

    return masthead + "".join(parts), toc


def render_toc(toc: List[Tuple[str, str, Optional[int]]]) -> str:
    items = []
    for anchor, label, badge in toc:
        badge_html = f'<span class="toc-badge">{badge}</span>' if badge else ""
        items.append(f'<li><a href="#{anchor}">{esc(label)}{badge_html}</a></li>')
    return "<ol>" + "".join(items) + "</ol>"


def load_template(template_dirs: List[Path]) -> Dict[str, str]:
    files = {}
    for name in TEMPLATE_FILES:
        for directory in [*template_dirs, DEFAULT_TEMPLATE_DIR]:
            candidate = directory / name
            if candidate.is_file():
                files[name] = candidate.read_text(encoding="utf-8")
                break
        else:
            raise SystemExit(f"render_brief: template file {name} not found in {DEFAULT_TEMPLATE_DIR}")
    return files


def script_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")


def render_html(data: Dict[str, Any], template_dirs: Optional[List[Path]] = None) -> str:
    tpl = load_template(template_dirs or [])
    content, toc = build_sections(data)
    vendored = SKILL_DIR / "brief" / "vendor" / "mermaid.min.js"
    meta = {
        "id": data.get("id", "SPEC"),
        "title": data.get("title", ""),
        "buildMode": data.get("buildMode", "step-by-step"),
        "decisionCount": len([d for d in as_list(data.get("decisions")) if isinstance(d, dict)]),
        "rendered": hashlib.sha1(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()[:12],
        "mermaid": {
            "local": vendored.as_uri() if vendored.is_file() else "",
            "cdn": MERMAID_CDN,
        },
    }
    values = {
        "PAGE_TITLE": esc(f"{meta['id']} — {meta['title']} · brief"),
        "STYLE": tpl["brief.css"],
        "SCRIPT": tpl["brief.js"].replace("</script", "<\\/script"),
        "TOC": render_toc(toc),
        "CONTENT": content,
        "META_JSON": script_json(meta),
    }
    # Single pass: substituted values are never scanned again for {{...}}.
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: values.get(m.group(1), m.group(0)), tpl["index.html"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Render brief.json to brief.html")
    parser.add_argument("input_json", help="Path to brief.json")
    parser.add_argument("output_html", help="Path to output brief.html")
    parser.add_argument(
        "--template-dir",
        action="append",
        default=[],
        help="Directory with index.html / brief.css / brief.js overrides (repeatable, first wins)",
    )
    parser.add_argument("--strict", action="store_true", help="Fail when the lint finds overlong text")
    args = parser.parse_args()

    in_path = Path(args.input_json)
    out_path = Path(args.output_html)
    try:
        data = json.loads(in_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit(f"Failed to read {in_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"Expected JSON object in {in_path}")

    warnings = lint(data)
    for warning in warnings:
        print(f"brief lint: {warning}", file=sys.stderr)
    if warnings and args.strict:
        raise SystemExit(f"render_brief: {len(warnings)} lint warning(s); shorten brief.json and render again")

    template_dirs = [Path(d) for d in args.template_dir if d]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_html(data, template_dirs), encoding="utf-8")
    print(f"Rendered HTML brief: {out_path}")


if __name__ == "__main__":
    main()
