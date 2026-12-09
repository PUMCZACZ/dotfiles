---
description: Actor 3, the architect — designs Code Shape (1 responsibility per class), splits small steps, generates interactive brief.html, and validates decisions.
argument-hint: "[ID]"
---

# /spec-architect `[ID]`

Actor 3, the **architect** (validator & Code Shape designer; also acts as planner at `light`).
Model tier: `resolve_model architect auto "$LEVEL" env` (`balanced` at `light`/`medium`, `strong` at `high`). HTML brief formatting can use `resolve_model html_brief auto "$LEVEL" env` (`fast`).

## Session
1. Source `flow.sh`, run `resolve_spec "$1"`, `open_note architect hard "Architect — how"`, `bump architect doing "architect started"`.
2. Follow the **Brief** below.
3. After generating `brief.html` with open decisions: `bump architect blocked "waiting on owner decisions in brief.html"`.
4. Once decisions are answered and settled: `bump developer doing "architect done: <one line>"`.

## Brief
Keep the **Goal Anchor** visible at all times. Your job is to define **clean Code Shape**, break work into small reviewable steps, and present any real decisions visually via `brief.html`.

### Work
In `notes/03-architect.md` (`## Work`):
1. **Goal Anchor Check:** Re-state the 1-line Goal Anchor and confirm every part of the plan serves it.
2. **Code Shape (Brownfield Guard):** List every class/file to create or touch, organized into **Steps** (1–2 cohesive classes/files per step).
   - Enforce **1 responsibility per class/action**.
   - Re-pin rules for the final footprint: `pin_rules <every path in Code Shape>`, then obey every rule in `## Rules` (never bundle 5 unrelated methods into one `Service`). Name the rule ids a step must respect next to that step. Name the feature-map section this ticket changes (or the new one it adds) so close can update it.
3. **Before → After Flow:** Clear step-by-step flow of how the feature works before vs after.
4. **Decision Points (max 3–5):** Only genuine product/architecture choices where two reasonable options exist. Routine defaults go into **Default Assumptions**.
5. **Gate Table:** Concrete verification commands (`commands.singleTest`, `commands.verify`, `commands.lint`, and any `gatePlaces` from `config.json`).

### Critic Pass (Before Owner Sees Brief, if `level != light`)
- Run 1 fresh `critic` (`resolve_model critic auto "$LEVEL" env`) with `references/critic.md`.
- The critic **must apply `rigor` (`$RIGOR`) and the Reachability Rule** (no hypothetical edge cases blocked upstream by validation/HTTP/middleware).
- Settle findings in `## Critique`.

### Clarify (Visual HTML Brief)
1. Write `$TDIR/brief.json` following `references/decision-briefs.md` (Goal Anchor, Before/After flow, Code Shape + Steps, max 3–5 Decision Cards with concrete examples, and Default Assumptions).
2. Run `render_brief` (from `flow.sh`) to generate `$TDIR/brief.html` and auto-open it in the browser.
3. In chat, give a short 3-line pointer: link to `brief.html` (`file://...`), summary of how many decisions await, and tell the owner they can pick options in the browser and click **"Kopiuj odpowiedzi dla agenta"** to paste back here.
4. When the owner replies, record their choices into `## Clarify`, `summary.md` (`## Decisions`), and update `buildMode` if they toggled it in the brief.

### Feedback
Write `## Code Shape` and `## Plan` (step-by-step checklist + Gate table) in `spec.md`, update `summary.md` (`## How`, `## Decisions`), and log `feedback written`.
