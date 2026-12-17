# Goal Anchor, Code Shape & HTML Decision Briefs

Clarify is designed for **fast owner understanding and visual clarity**, not walls of 30 terminal questions.

## 1. The Goal Anchor (North Star)

Every spec opens with `## Goal Anchor` in `spec.md` and at the top of `brief.html`:
- **Cel:** 1 clear sentence explaining what problem we solve and why.
- **Gotowe:** 2–4 observable product behaviors that prove it works, as `AC1…` lines in `spec.md` (`references/workflow.md`).
- **Poza zakresem:** explicit exclusions so scope cannot creep.

If a proposed question or code change drifts from the Goal Anchor, stop and verify with the owner.

## 2. Code Shape (Required Before Coding in Medium/High or Brownfield)

Before any code is written, the Architect defines **Code Shape**:
- Each class/module/action gets **1 clear responsibility**.
- Explicitly reject multi-purpose God-Services (e.g., never bundle 5 unrelated methods into `XyzService`).
- Explicitly name the pinned rules (`## Rules`, from `pin_rules`) that the Code Shape must respect, and the legacy anti-patterns nearby that must **not** be imitated.
- Group classes into small build **steps** (1–2 files/classes per step) so `step-by-step` checkpoints stay fast and readable.

## 3. Short Text, Pictures Over Prose

The brief is read in one minute. Every field is a line, not a paragraph:
- Ask at most **3–5 genuine decisions** per round (2 max at `light`).
- Routine defaults go into **Default Assumptions** (collapsed in `brief.html`), NOT into the main questions.
- Every decision card includes:
  - Concrete product problem & consequence (one or two sentences)
  - One small real/illustrative product example
  - 2–3 clear options, recommended first, with explicit **Plus** and **Koszt** (a few words each)
- When you need more than a sentence to explain *how something flows*, draw it: `flow.diagram` or `diagrams[]` (Mermaid). A diagram replaces text, it is not added on top of it.
- `render_brief` prints `brief lint:` warnings for every field over its limit (purpose 220 chars, problem 240, example 200, option label 80, plus/koszt 120, flow step 60/110, responsibility 140, max 4 done / 4 out of scope / 6 flow steps / 6 facts / 8 assumptions / 3 diagrams, Mermaid 40 lines). **Fix every warning in `brief.json` and render again** before showing the brief; never edit `brief.html`.

## 4. `brief.json` Schema (Input for `scripts/render_brief.py`)

Write `.spec-flow/tickets/<ID>-<slug>/brief.json` using this schema (a `fast` tier model may populate this JSON from the Architect's plan):

```json
{
  "id": "CP-12",
  "title": "Retry failed webhooks",
  "level": "medium",
  "rigor": "pragmatic",
  "buildMode": "step-by-step",
  "northStar": {
    "purpose": "Retry timed-out customer webhooks without blocking the HTTP request.",
    "done": [
      "Failed webhook returns 202 and retries up to 3 times with backoff",
      "After 3 failures, marks delivery as failed and logs reason"
    ],
    "outOfScope": [
      "Admin UI retry button",
      "Changing webhook signing format"
    ]
  },
  "flow": {
    "diagram": "sequenceDiagram\n  participant C as Controller\n  participant Q as Queue\n  participant W as SendWebhookAction\n  C->>Q: dispatch(DispatchWebhookJob)\n  C-->>Client: 202 Accepted\n  Q->>W: handle()\n  W--xQ: 5xx / timeout\n  Note over Q: backoff 30s, 120s, 300s",
    "before": [
      { "label": "Controller sends HTTP POST", "detail": "Blocks request; timeout drops event permanently" }
    ],
    "after": [
      { "label": "Controller dispatches DispatchWebhookJob", "detail": "Returns immediately" },
      { "label": "Queue worker runs SendWebhookAction", "detail": "Retries 3x on 5xx/timeout" }
    ]
  },
  "diagrams": [
    {
      "title": "Stany dostawy",
      "caption": "Kolumna status na webhook_deliveries",
      "mermaid": "stateDiagram-v2\n  [*] --> pending\n  pending --> delivered: 2xx\n  pending --> retrying: 5xx / timeout\n  retrying --> failed: 3. porażka"
    }
  ],
  "codeShape": [
    {
      "step": 1,
      "action": "create",
      "symbol": "SendWebhookAction",
      "path": "app/Actions/Webhooks/SendWebhookAction.php",
      "responsibility": "Single responsibility: execute one HTTP POST delivery and throw on transient error."
    },
    {
      "step": 2,
      "action": "create",
      "symbol": "DispatchWebhookJob",
      "path": "app/Jobs/DispatchWebhookJob.php",
      "responsibility": "Queue wrapper with backoff policy delegating delivery to SendWebhookAction."
    }
  ],
  "constraints": [
    "Route POST /api/webhooks/test already validates payload via WebhookRequest (app/Http/Requests/WebhookRequest.php:18)"
  ],
  "decisions": [
    {
      "id": "D1",
      "title": "Gdzie zapisywać status prób?",
      "problem": "Obecnie brak informacji, ile razy próbowano dostarczyć webhook.",
      "example": "Klient X ma przerwę 2 min — po 3. próbie support pyta, co się stało.",
      "options": [
        {
          "key": "A",
          "label": "Kolumna attempts + last_error na webhook_deliveries",
          "recommended": true,
          "benefit": "Prosta migracja, szybki odczyt ostatniego błędu",
          "cost": "Brak historii każdej pojedynczej próby"
        },
        {
          "key": "B",
          "label": "Osobna tabela webhook_delivery_attempts",
          "recommended": false,
          "benefit": "Pełny audyt każdej próby",
          "cost": "Dodatkowa tabela, model i zapytania"
        }
      ]
    }
  ],
  "assumptions": [
    {
      "id": "A1",
      "assumption": "Backoff: 30s, 120s, 300s (max 3 próby)",
      "reason": "Pragmatyczny standard dla webhooków HTTP"
    }
  ]
}
```

Optional fields: `flow.diagram` (Mermaid, drawn above the before/after steps), `diagrams[]` (`title`, `caption`, `mermaid`; at most 3). `action` is `create` | `modify` | `delete`.

### Mermaid rules

- Write the diagram as a plain Mermaid string in the JSON (`\n` for new lines); no ```` ``` ```` fences, no HTML.
- Prefer `flowchart LR`/`TD`, `sequenceDiagram`, `stateDiagram-v2`, `erDiagram`. One idea per diagram, ≤ 12 nodes, short labels.
- Quote labels with spaces or symbols: `A["POST /api/webhooks"]`. Avoid `;` and unbalanced brackets in labels.
- A syntax error does not break the page: the card shows the error and the source, so read the brief once after rendering and fix it.

## 5. Rendering

`render_brief` builds `brief.html` from the template in `<skill>/brief/`: `index.html` (layout), `brief.css` (style, light/dark), `brief.js` (diagrams, options, sending). The agent only writes `brief.json`; it never writes HTML. A repo can restyle every brief by copying any of the three files into `.spec-flow/brief/` and editing it (the class names and ids `brief.js` relies on are listed at its top).

Mermaid is drawn in the browser from the copy shipped with the skill (`brief/vendor/mermaid.min.js`, served by `brief_wait`, or loaded from disk when the file is opened directly), and from the CDN only when neither exists.

## 6. Answers Go Straight Back to the Session

After `render_brief`, run `brief_wait`. It serves the brief on `127.0.0.1` with a random token, opens it in the browser and blocks. When the owner clicks **Wyślij do agenta**, it writes `answers.md` + `answers.json` into the ticket, prints the answers on stdout and exits 0. How the waiting agent wakes up depends on the tool:

| Agent | How to run `brief_wait` |
|---|---|
| Claude Code | Bash tool with `run_in_background: true`, then end the turn. The command's exit re-invokes the session with the answers. Do not poll. |
| Antigravity, Codex, other agents that can wait on a long-running command | Run it as a long-running/background command and wait for it to finish (check its status, don't re-run it). |
| Terminal agents that cannot be woken by a finished command | `brief_wait --push auto` started in the background (`nohup ... &`): on answer it also types `Odpowiedzi z brief.html dla <ID> są w …/answers.md — wczytaj je i kontynuuj /spec <ID>.` + Enter into the agent's pane (Rex via `$REX_BLOCK`, else tmux via `$TMUX_PANE`). Set `defaults.briefPush` to make it the repo default. Never combine `--push` with a waiting Claude Code background task (the answers would arrive twice). |

If the page was opened without the server (file://, or the server timed out), the button turns into **Kopiuj odpowiedzi dla agenta** and the owner pastes the answers into chat as before. Rendering a new brief stops the server still waiting on the old one.

On resume (`/spec <ID>` or the wake-up), run `brief_answers`: when it prints answers, record them (see `references/decisions.md`), then `brief_answers --consume`.
