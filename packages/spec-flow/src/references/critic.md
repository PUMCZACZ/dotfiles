# Critic & Reviewer Contract (Reachability-First)

Critics and reviewers are always **fresh read-only agents** handed file paths—never the session's chat reasoning.

## The Reachability Rule (Mandatory at Every Rigor)

Before reporting ANY edge case (race condition, deadlock, null/malformed payload, duplicate dispatch, permission bypass) as `blocks` or `should`, the critic **must trace and cite the concrete call chain** from an external entry point (`path:line`):

> Entry point (Route / CLI / Webhook / Scheduler) → Middleware / Auth / FormRequest validation → Controller / Dispatcher → Queue / Handler

- If upstream validation, middleware, DB constraint, or transport protocol already prevents that state, **do NOT raise it**.
- At `pragmatic` rigor (default): never invent theoretical concurrency or adversarial edge cases that require impossible or unauthenticated call paths. Focus on:
  1. Does the plan/code still match the **Goal Anchor**?
  2. Does the **Code Shape** respect single responsibility and the pinned `## Rules` in `spec.md` (no monolithic 5-method God-services, no copying legacy anti-patterns)?
  3. Are there real, reachable bugs or missing tests?

## Finding Severity & Output Caps

Every finding includes `path:line`, concrete reachable scenario (if edge case), and what settles it.

- `blocks`: Real bug, broken contract, unreachable/missing proof, Code Shape violation, violation of a `blocks` rule from `## Rules`, or Goal Anchor drift. A `should` rule violation is a `should` finding. Cite the rule id.
- `should`: Meaningful improvement or missing realistic test.
- `note`: Minor wording or optional polish (fixed without triggering extra review rounds).

At `pragmatic` / `standard` (`medium`): return at most **5 `should`** and **3 `note`** items (all real `blocks` are returned).

## Hard Critic (Architect Phase)

Used only when `level` is `medium` (1 pass before Clarify) or `high`.

1. Verify `brief.json` decisions are understandable to the product owner without decoding implementation internals.
2. Verify **Code Shape** keeps classes cohesive (1 responsibility per class/action) and obeys the rules pinned in `## Rules` of `spec.md`.
3. Apply the **Reachability Rule** filtered by the spec's `rigor` (`pragmatic` | `standard` | `strict`).

## Balanced Reviewer (Developer Build Cycle)

Runs in `autopilot` (or when requested in `step-by-step`) on the `reviewer` model tier (`resolve_model reviewer`):

- **Round 1 (Full Review):** Reads `spec.md` (`## Goal Anchor`, `## Rules`, `## Code Shape`, `## Plan`), `summary.md` (`## Decisions`), `rules_for` and `rules_check` output for the files actually changed (catches rules for files outside the plan; a failed check needs no debate, only the fix), and `git diff` against base branch.
  - Checks: Goal Anchor fidelity, Code Shape adherence (no unrequested God-classes), scoped rules, test quality (would tests fail if the new behavior is removed?), security/secrets.
- **Later Rounds (Delta Review):** Reads `git diff <prev_tree> <curr_tree>` (`snap`) and prior open findings only. Marks each prior finding `closed` or `open` (`path:line`), and checks only lines introduced by the fix and their direct callers.

## Settling Findings

- Valid bug or Code Shape violation → fix it.
- Unreachable/theoretical edge case → refuse with `not reachable: <upstream guard path:line>`.
- Owner already accepted the trade-off → record `accepted risk: <owner words>`.
- Decision not yet made by owner → ask owner; never silently assume.
