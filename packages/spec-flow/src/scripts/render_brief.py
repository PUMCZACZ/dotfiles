#!/usr/bin/env python3
"""Render a self-contained, interactive HTML decision brief from brief.json."""

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any, Dict, List


def esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def render_list(items: List[Any], empty_text: str = "Brak") -> str:
    if not items:
        return f'<li class="muted">{esc(empty_text)}</li>'
    return "\n".join(f"<li>{esc(item)}</li>" for item in items)


def render_flow_steps(steps: List[Any]) -> str:
    if not steps:
        return '<div class="muted">Nie zdefiniowano kroków</div>'
    parts = []
    for idx, step in enumerate(steps):
        if isinstance(step, dict):
            label = step.get("label") or step.get("title") or str(step)
            detail = step.get("detail", "")
        else:
            label = str(step)
            detail = ""
        detail_html = f'<div class="flow-detail">{esc(detail)}</div>' if detail else ""
        parts.append(
            f'<div class="flow-node"><span class="flow-num">{idx + 1}</span>'
            f'<div><div class="flow-label">{esc(label)}</div>{detail_html}</div></div>'
        )
    return "\n".join(parts)


def render_code_shape(shape: List[Dict[str, Any]]) -> str:
    if not shape:
        return '<div class="card muted">Brak planowanych zmian w strukturze klas (np. drobny fix).</div>'
    cards = []
    for idx, item in enumerate(shape):
        step_num = item.get("step", idx + 1)
        path = item.get("path", "")
        name = item.get("symbol") or item.get("name") or Path(path).name or f"Komponent {idx + 1}"
        resp = item.get("responsibility", "")
        action = item.get("action", "create")
        badge_cls = {
            "create": "badge-green",
            "modify": "badge-amber",
            "delete": "badge-red",
        }.get(str(action).lower(), "badge-neutral")
        cards.append(
            f"""
            <div class="shape-card">
              <div class="shape-head">
                <span class="badge badge-step">Krok {esc(step_num)}</span>
                <span class="badge {badge_cls}">{esc(action)}</span>
                <code class="shape-name">{esc(name)}</code>
              </div>
              <div class="shape-path"><code>{esc(path)}</code></div>
              <div class="shape-resp">{esc(resp)}</div>
            </div>
            """
        )
    return "\n".join(cards)


def render_decisions(decisions: List[Dict[str, Any]]) -> str:
    if not decisions:
        return (
            '<div class="card muted">'
            "Brak otwartych pytań decyzyjnych — możesz od razu zatwierdzić plan i przejść do implementacji."
            "</div>"
        )
    blocks = []
    for idx, dec in enumerate(decisions):
        did = dec.get("id") or f"D{idx + 1}"
        title = dec.get("title") or dec.get("question") or f"Decyzja {did}"
        problem = dec.get("problem", "")
        example = dec.get("example", "")
        options = dec.get("options", [])

        opt_html = []
        for oidx, opt in enumerate(options):
            key = opt.get("key") or chr(65 + oidx)
            label = opt.get("label", "")
            rec = bool(opt.get("recommended", False))
            benefit = opt.get("benefit", "")
            cost = opt.get("cost", "")
            rec_badge = '<span class="badge badge-rec">Rekomendowane</span>' if rec else ""
            checked_attr = "checked" if rec else ""
            rec_cls = "is-recommended" if rec else ""
            opt_html.append(
                f"""
                <label class="option-card {rec_cls}">
                  <input type="radio" name="decision-{esc(did)}" value="{esc(key)}"
                         data-did="{esc(did)}" data-label="{esc(label)}" {checked_attr}>
                  <div class="option-body">
                    <div class="option-top">
                      <span class="option-key">{esc(key)}</span>
                      <span class="option-label">{esc(label)}</span>
                      {rec_badge}
                    </div>
                    <div class="option-meta">
                      <span class="meta-pro"><strong>Plus:</strong> {esc(benefit)}</span>
                      <span class="meta-con"><strong>Koszt/ryzyko:</strong> {esc(cost)}</span>
                    </div>
                  </div>
                </label>
                """
            )

        example_box = (
            f'<div class="example-box"><strong>Przykład z produktu:</strong> {esc(example)}</div>'
            if example
            else ""
        )
        problem_box = f'<p class="dec-problem">{esc(problem)}</p>' if problem else ""
        blocks.append(
            f"""
            <article class="card decision-card" data-decision-id="{esc(did)}" data-decision-title="{esc(title)}">
              <div class="dec-header">
                <span class="badge badge-id">{esc(did)}</span>
                <h3>{esc(title)}</h3>
              </div>
              {problem_box}
              {example_box}
              <div class="options-list">
                {''.join(opt_html)}
              </div>
              <div class="custom-note">
                <label for="note-{esc(did)}">Własna uwaga / zmiana do {esc(did)} (opcjonalnie):</label>
                <textarea id="note-{esc(did)}" rows="2" placeholder="Np. Wybieram A, ale zapisz logi do osobnej tabeli..."></textarea>
              </div>
            </article>
            """
        )
    return "\n".join(blocks)


def render_assumptions(assumptions: List[Dict[str, Any]]) -> str:
    if not assumptions:
        return ""
    rows = []
    for idx, item in enumerate(assumptions):
        if isinstance(item, str):
            aid = f"A{idx + 1}"
            text = item
            reason = ""
        else:
            aid = item.get("id") or f"A{idx + 1}"
            text = item.get("assumption") or item.get("text") or ""
            reason = item.get("reason", "")
        reason_html = f'<div class="muted small">{esc(reason)}</div>' if reason else ""
        rows.append(
            f"""
            <div class="assumption-row" data-aid="{esc(aid)}" data-atext="{esc(text)}">
              <label class="assumption-check">
                <input type="checkbox" class="override-chk" data-aid="{esc(aid)}">
                <span>Chcę to zmienić</span>
              </label>
              <div class="assumption-text">
                <div><strong>{esc(aid)}:</strong> {esc(text)}</div>
                {reason_html}
                <input type="text" class="assumption-note hidden" id="anote-{esc(aid)}"
                       placeholder="Napisz, jak ma być zamiast tego...">
              </div>
            </div>
            """
        )
    return f"""
    <section class="section">
      <details class="card">
        <summary class="assumptions-summary">
          <span>Domyślne założenia ({len(assumptions)}) — przyjęte pragmatycznie, kliknij aby przejrzeć lub zmienić</span>
        </summary>
        <div class="assumptions-body">
          {''.join(rows)}
        </div>
      </details>
    </section>
    """


def render_html(data: Dict[str, Any]) -> str:
    spec_id = data.get("id", "SPEC")
    title = data.get("title", "Bez tytułu")
    level = data.get("level", "medium")
    rigor = data.get("rigor", "pragmatic")
    build_mode = data.get("buildMode", "step-by-step")
    north_star = data.get("northStar", {})
    purpose = north_star.get("purpose") or data.get("summary", "")
    done_list = north_star.get("done", [])
    out_list = north_star.get("outOfScope", [])
    flow = data.get("flow", {})
    before_steps = flow.get("before", [])
    after_steps = flow.get("after", [])
    code_shape = data.get("codeShape", [])
    decisions = data.get("decisions", [])
    assumptions = data.get("assumptions", [])
    constraints = data.get("constraints", [])

    constraints_html = ""
    if constraints:
        constraints_html = f"""
        <section class="section">
          <h2>Fakty z kodu i ograniczenia (Research)</h2>
          <div class="card">
            <ul class="clean-list">{render_list(constraints)}</ul>
          </div>
        </section>
        """

    safe_json = json.dumps(
        {
            "id": spec_id,
            "title": title,
            "decisionCount": len(decisions),
            "buildMode": build_mode,
        }
    ).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="pl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(spec_id)} — {esc(title)} | Spec Flow Brief</title>
  <style>
    :root {{
      --bg: #f6f7f9;
      --surface: #ffffff;
      --surface-alt: #f0f3f7;
      --text: #18202c;
      --muted: #5a6678;
      --border: #dce2ea;
      --accent: #2563eb;
      --accent-soft: #eff6ff;
      --green: #15803d;
      --green-soft: #dcfce7;
      --amber: #b45309;
      --amber-soft: #fef3c7;
      --red: #b91c1c;
      --red-soft: #fee2e2;
      --shadow: 0 2px 10px rgba(15, 23, 42, 0.06);
    }}
    [data-theme="dark"] {{
      --bg: #0f141c;
      --surface: #18202c;
      --surface-alt: #1f2937;
      --text: #e6edf5;
      --muted: #9aa7b8;
      --border: #2c3849;
      --accent: #60a5fa;
      --accent-soft: rgba(59, 130, 246, 0.14);
      --green: #4ade80;
      --green-soft: rgba(34, 197, 94, 0.15);
      --amber: #fbbf24;
      --amber-soft: rgba(245, 158, 11, 0.15);
      --red: #f87171;
      --red-soft: rgba(239, 68, 68, 0.15);
      --shadow: 0 4px 16px rgba(0, 0, 0, 0.35);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding-bottom: 92px;
    }}
    .container {{
      max-width: 1040px;
      margin: 0 auto;
      padding: 24px 20px;
    }}
    .topbar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      margin-bottom: 16px;
    }}
    .badges {{
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      align-items: center;
    }}
    .badge {{
      display: inline-flex;
      align-items: center;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface);
    }}
    .badge-id {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
    .badge-rec {{ background: var(--green-soft); color: var(--green); border-color: transparent; }}
    .badge-step {{ background: var(--accent-soft); color: var(--accent); border-color: transparent; }}
    .badge-green {{ background: var(--green-soft); color: var(--green); border-color: transparent; }}
    .badge-amber {{ background: var(--amber-soft); color: var(--amber); border-color: transparent; }}
    .badge-red {{ background: var(--red-soft); color: var(--red); border-color: transparent; }}
    .badge-neutral {{ background: var(--surface-alt); color: var(--text); }}
    .theme-btn {{
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      padding: 6px 12px;
      border-radius: 8px;
      cursor: pointer;
      font-size: 13px;
    }}
    .north-star {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-left: 5px solid var(--accent);
      border-radius: 12px;
      padding: 20px 22px;
      box-shadow: var(--shadow);
      margin-bottom: 24px;
    }}
    .north-star h1 {{
      margin: 0 0 8px 0;
      font-size: 24px;
      line-height: 1.25;
    }}
    .purpose {{
      margin: 0 0 16px 0;
      font-size: 16px;
      color: var(--text);
    }}
    .ns-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 16px;
    }}
    .ns-box {{
      background: var(--surface-alt);
      border-radius: 8px;
      padding: 12px 14px;
    }}
    .ns-box h4 {{
      margin: 0 0 6px 0;
      font-size: 13px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
    }}
    .section {{ margin-bottom: 26px; }}
    .section h2 {{
      font-size: 18px;
      margin: 0 0 12px 0;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 18px;
      box-shadow: var(--shadow);
    }}
    .flow-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 16px;
    }}
    .flow-col h3 {{
      margin: 0 0 12px 0;
      font-size: 15px;
      color: var(--muted);
    }}
    .flow-node {{
      display: flex;
      gap: 10px;
      align-items: flex-start;
      padding: 10px 12px;
      background: var(--surface-alt);
      border-radius: 8px;
      margin-bottom: 8px;
    }}
    .flow-num {{
      width: 24px;
      height: 24px;
      border-radius: 50%;
      background: var(--accent);
      color: #fff;
      font-size: 12px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .flow-label {{ font-weight: 600; font-size: 14px; }}
    .flow-detail {{ font-size: 13px; color: var(--muted); margin-top: 2px; }}
    .shape-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
      gap: 12px;
    }}
    .shape-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px;
      box-shadow: var(--shadow);
    }}
    .shape-head {{
      display: flex;
      gap: 6px;
      align-items: center;
      flex-wrap: wrap;
      margin-bottom: 6px;
    }}
    .shape-name {{ font-weight: 700; font-size: 14px; }}
    .shape-path {{ font-size: 12px; color: var(--muted); margin-bottom: 6px; word-break: break-all; }}
    .shape-resp {{ font-size: 14px; }}
    .decision-card {{ margin-bottom: 16px; }}
    .dec-header {{
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 8px;
    }}
    .dec-header h3 {{ margin: 0; font-size: 17px; }}
    .dec-problem {{ margin: 0 0 10px 0; }}
    .example-box {{
      background: var(--accent-soft);
      border-radius: 8px;
      padding: 10px 12px;
      font-size: 14px;
      margin-bottom: 12px;
    }}
    .options-list {{ display: grid; gap: 10px; }}
    .option-card {{
      display: flex;
      gap: 12px;
      align-items: flex-start;
      padding: 12px;
      border: 1px solid var(--border);
      border-radius: 10px;
      cursor: pointer;
      transition: border-color 0.15s, background 0.15s;
    }}
    .option-card:hover {{ border-color: var(--accent); }}
    .option-card.is-selected {{
      border-color: var(--accent);
      background: var(--accent-soft);
    }}
    .option-card input[type="radio"] {{ margin-top: 4px; }}
    .option-body {{ flex: 1; }}
    .option-top {{
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
      margin-bottom: 4px;
    }}
    .option-key {{
      font-weight: 700;
      background: var(--surface-alt);
      border-radius: 6px;
      padding: 1px 7px;
      font-size: 12px;
    }}
    .option-label {{ font-weight: 600; }}
    .option-meta {{
      display: flex;
      gap: 14px;
      flex-wrap: wrap;
      font-size: 13px;
      color: var(--muted);
    }}
    .custom-note {{ margin-top: 12px; }}
    .custom-note label {{
      display: block;
      font-size: 12px;
      color: var(--muted);
      margin-bottom: 4px;
    }}
    textarea, input[type="text"] {{
      width: 100%;
      border: 1px solid var(--border);
      background: var(--surface-alt);
      color: var(--text);
      border-radius: 8px;
      padding: 8px 10px;
      font-family: inherit;
      font-size: 13px;
    }}
    .assumptions-summary {{
      cursor: pointer;
      font-weight: 600;
      font-size: 15px;
    }}
    .assumptions-body {{
      margin-top: 14px;
      display: grid;
      gap: 10px;
    }}
    .assumption-row {{
      display: flex;
      gap: 14px;
      align-items: flex-start;
      padding: 10px;
      border-radius: 8px;
      background: var(--surface-alt);
    }}
    .assumption-check {{
      display: flex;
      gap: 6px;
      align-items: center;
      font-size: 12px;
      white-space: nowrap;
      cursor: pointer;
      color: var(--muted);
    }}
    .assumption-text {{ flex: 1; font-size: 14px; }}
    .assumption-note {{ margin-top: 8px; }}
    .clean-list {{ margin: 0; padding-left: 18px; }}
    .clean-list li {{ margin-bottom: 4px; }}
    .muted {{ color: var(--muted); }}
    .small {{ font-size: 12px; }}
    .hidden {{ display: none; }}
    .sticky-bar {{
      position: fixed;
      left: 0;
      right: 0;
      bottom: 0;
      background: var(--surface);
      border-top: 1px solid var(--border);
      padding: 12px 20px;
      display: flex;
      justify-content: center;
      box-shadow: 0 -4px 16px rgba(0, 0, 0, 0.08);
      z-index: 50;
    }}
    .sticky-inner {{
      width: 100%;
      max-width: 1040px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }}
    .bar-controls {{
      display: flex;
      gap: 10px;
      align-items: center;
      flex-wrap: wrap;
    }}
    select {{
      border: 1px solid var(--border);
      background: var(--surface-alt);
      color: var(--text);
      padding: 8px 10px;
      border-radius: 8px;
      font-size: 13px;
    }}
    .copy-btn {{
      background: var(--accent);
      color: #fff;
      border: none;
      padding: 10px 18px;
      border-radius: 8px;
      font-weight: 600;
      font-size: 14px;
      cursor: pointer;
    }}
    .copy-btn:hover {{ opacity: 0.92; }}
    .copy-status {{
      font-size: 13px;
      color: var(--green);
      font-weight: 600;
    }}
  </style>
</head>
<body>
  <div class="container">
    <div class="topbar">
      <div class="badges">
        <span class="badge badge-id">{esc(spec_id)}</span>
        <span class="badge">Poziom: {esc(level)}</span>
        <span class="badge">Rygor: {esc(rigor)}</span>
        <span class="badge">Budowanie: {esc(build_mode)}</span>
      </div>
      <button class="theme-btn" id="themeToggle" type="button">Motyw: Jasny / Ciemny</button>
    </div>

    <header class="north-star">
      <h1>{esc(title)}</h1>
      <p class="purpose"><strong>Cel (Kotwica):</strong> {esc(purpose)}</p>
      <div class="ns-grid">
        <div class="ns-box">
          <h4>Co oznacza „Gotowe”</h4>
          <ul class="clean-list">{render_list(done_list, "Zdefiniuj po odpowiedziach")}</ul>
        </div>
        <div class="ns-box">
          <h4>Poza zakresem (NIE robimy)</h4>
          <ul class="clean-list">{render_list(out_list, "Brak jawnych wykluczeń")}</ul>
        </div>
      </div>
    </header>

    <section class="section">
      <h2>Jak to działa: Przed vs Po</h2>
      <div class="flow-grid">
        <div class="card flow-col">
          <h3>Teraz (Przed zmianą)</h3>
          {render_flow_steps(before_steps)}
        </div>
        <div class="card flow-col">
          <h3>Docelowo (Po zmianie)</h3>
          {render_flow_steps(after_steps)}
        </div>
      </div>
    </section>

    <section class="section">
      <h2>Planowany kształt kodu (Code Shape &amp; Kroki)</h2>
      <div class="shape-grid">
        {render_code_shape(code_shape)}
      </div>
    </section>

    {constraints_html}

    <section class="section">
      <h2>Decyzje do podjęcia ({len(decisions)})</h2>
      {render_decisions(decisions)}
    </section>

    {render_assumptions(assumptions)}
  </div>

  <div class="sticky-bar">
    <div class="sticky-inner">
      <div id="selectionSummary" class="muted small"></div>
      <div class="bar-controls">
        <label class="small muted" for="buildModeSelect">Tryb kodu:</label>
        <select id="buildModeSelect">
          <option value="step-by-step" {"selected" if build_mode == "step-by-step" else ""}>step-by-step (przegląd po kroku)</option>
          <option value="autopilot" {"selected" if build_mode == "autopilot" else ""}>autopilot (całość automatycznie)</option>
        </select>
        <button class="copy-btn" id="copyBtn" type="button">Kopiuj odpowiedzi dla agenta</button>
        <span class="copy-status" id="copyStatus"></span>
      </div>
    </div>
  </div>

  <script>
    const META = {safe_json};
    const root = document.documentElement;
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {{
      root.setAttribute('data-theme', 'dark');
    }}
    document.getElementById('themeToggle').addEventListener('click', () => {{
      const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
    }});

    function refreshSelectedStyles() {{
      document.querySelectorAll('.option-card').forEach(card => {{
        const radio = card.querySelector('input[type="radio"]');
        card.classList.toggle('is-selected', Boolean(radio && radio.checked));
      }});
      const total = META.decisionCount;
      const picked = document.querySelectorAll('.decision-card input[type="radio"]:checked').length;
      document.getElementById('selectionSummary').textContent =
        total > 0 ? `Zaznaczono decyzji: ${{picked}} / ${{total}}` : 'Gotowe do zatwierdzenia planu';
    }}

    document.querySelectorAll('.decision-card input[type="radio"]').forEach(r => {{
      r.addEventListener('change', refreshSelectedStyles);
    }});

    document.querySelectorAll('.override-chk').forEach(chk => {{
      chk.addEventListener('change', () => {{
        const aid = chk.getAttribute('data-aid');
        const input = document.getElementById('anote-' + aid);
        if (input) {{
          input.classList.toggle('hidden', !chk.checked);
        }}
      }});
    }});

    function buildMarkdownAnswer() {{
      const lines = [];
      lines.push(`### Odpowiedzi do ${{META.id}} — ${{META.title}}`);
      lines.push(`- **Tryb kodowania:** ${{document.getElementById('buildModeSelect').value}}`);
      document.querySelectorAll('.decision-card').forEach(card => {{
        const did = card.getAttribute('data-decision-id');
        const dtitle = card.getAttribute('data-decision-title');
        const checked = card.querySelector('input[type="radio"]:checked');
        const noteEl = document.getElementById('note-' + did);
        const note = noteEl ? noteEl.value.trim() : '';
        if (checked) {{
          const optVal = checked.value;
          const optLabel = checked.getAttribute('data-label') || '';
          lines.push(`- **${{did}} (${{dtitle}}):** ${{optVal}} — ${{optLabel}}`);
        }} else {{
          lines.push(`- **${{did}} (${{dtitle}}):** nie wybrano`);
        }}
        if (note) {{
          lines.push(`  - Uwaga: ${{note}}`);
        }}
      }});
      const overrides = [];
      document.querySelectorAll('.assumption-row').forEach(row => {{
        const chk = row.querySelector('.override-chk');
        if (chk && chk.checked) {{
          const aid = row.getAttribute('data-aid');
          const atext = row.getAttribute('data-atext');
          const noteEl = document.getElementById('anote-' + aid);
          const note = noteEl ? noteEl.value.trim() : '';
          overrides.push(`  - **${{aid}}** (${{atext}}) -> Zmiana: ${{note || 'do doprecyzowania'}}`);
        }}
      }});
      if (overrides.length > 0) {{
        lines.push('- **Zmiany w domyślnych założeniach:**');
        lines.push(...overrides);
      }}
      lines.push('');
      lines.push('Zatwierdzam plan i Code Shape — możesz przejść dalej.');
      return lines.join('\\n');
    }}

    function fallbackCopy(text) {{
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      try {{
        document.execCommand('copy');
        return true;
      }} catch (e) {{
        return false;
      }} finally {{
        document.body.removeChild(ta);
      }}
    }}

    document.getElementById('copyBtn').addEventListener('click', async () => {{
      const text = buildMarkdownAnswer();
      let ok = false;
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        try {{
          await navigator.clipboard.writeText(text);
          ok = true;
        }} catch (e) {{
          ok = fallbackCopy(text);
        }}
      }} else {{
        ok = fallbackCopy(text);
      }}
      const st = document.getElementById('copyStatus');
      st.textContent = ok ? 'Skopiowano! Wklej w czacie.' : 'Nie udało się skopiować — zaznacz z konsoli.';
      if (!ok) {{
        console.log(text);
      }}
      setTimeout(() => {{ st.textContent = ''; }}, 4000);
    }});

    refreshSelectedStyles();
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Render brief.json to brief.html")
    parser.add_argument("input_json", help="Path to brief.json")
    parser.add_argument("output_html", help="Path to output brief.html")
    args = parser.parse_args()

    in_path = Path(args.input_json)
    out_path = Path(args.output_html)
    try:
        with in_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:
        raise SystemExit(f"Failed to read {in_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise SystemExit(f"Expected JSON object in {in_path}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_html(data), encoding="utf-8")
    print(f"Rendered HTML brief: {out_path}")


if __name__ == "__main__":
    main()
