# Goal Anchor, Code Shape & HTML Decision Briefs

Clarify is designed for **fast owner understanding and visual clarity**, not walls of 30 terminal questions.

## 1. The Goal Anchor (North Star)

Every spec opens with `## Goal Anchor` in `spec.md` and at the top of `brief.html`:
- **Cel:** 1 clear sentence explaining what problem we solve and why.
- **Gotowe:** 2–4 observable product behaviors that prove it works.
- **Poza zakresem:** explicit exclusions so scope cannot creep.

If a proposed question or code change drifts from the Goal Anchor, stop and verify with the owner.

## 2. Code Shape (Required Before Coding in Medium/High or Brownfield)

Before any code is written, the Architect defines **Code Shape**:
- Each class/module/action gets **1 clear responsibility**.
- Explicitly reject multi-purpose God-Services (e.g., never bundle 5 unrelated methods into `XyzService`).
- Explicitly name the pinned rules (`## Rules`, from `pin_rules`) that the Code Shape must respect, and the legacy anti-patterns nearby that must **not** be imitated.
- Group classes into small build **steps** (1–2 files/classes per step) so `step-by-step` checkpoints stay fast and readable.

## 3. Question Limits & Framing

- Ask at most **3–5 genuine decisions** per round (2 max at `light`).
- Routine defaults go into **Default Assumptions** (collapsible section in `brief.html`), NOT into the main questions.
- Every decision card includes:
  - Concrete product problem & consequence
  - One small real/illustrative product example
  - 2–3 clear options, recommended first, with explicit **Plus** and **Koszt/ryzyko**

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
    "before": [
      { "label": "Controller sends HTTP POST", "detail": "Blocks request; timeout drops event permanently" }
    ],
    "after": [
      { "label": "Controller dispatches DispatchWebhookJob", "detail": "Returns immediately" },
      { "label": "Queue worker runs SendWebhookAction", "detail": "Retries 3x on 5xx/timeout" }
    ]
  },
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

Then run `render_brief` (from `flow.sh`) to generate and auto-open `brief.html`.
