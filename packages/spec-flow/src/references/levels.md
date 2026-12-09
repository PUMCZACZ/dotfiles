# Levels, Rigor, Build Modes, and Model Routing

Three independent dials control how heavy, strict, and autonomous a spec runs:

1. **`level`** (`light` | `medium` | `high`) — scope and planning depth.
2. **`rigor`** (`pragmatic` | `standard` | `strict`) — edge-case strictness for critics (`references/critic.md`).
3. **`buildMode`** (`step-by-step` | `autopilot`) — whether the developer pauses after each small step (`references/build-cycle.md`).

---

## 1. Levels (`light` | `medium` | `high`)

The level reflects blast radius and reversibility, NOT line count or routine framework usage.

| | `light` | `medium` (default) | `high` |
|---|---|---|---|
| **When to use** | Single local area, known files, easy to reverse (UI tweak, copy, validation, 1-file fix) | Feature or refactor within existing boundaries, 1–2 areas, internal jobs/endpoints | Breaking public/external API contract, destructive DB migration, auth/permissions, billing/money, irreversible rollout |
| **Thinking phase** | Fast Goal Anchor + Architect as planner (skips separate Analyst/Researcher notes) | Fast Analyst/Researcher + Architect (Code Shape + HTML Brief) | Full Analyst → Researcher → Architect (Code Shape + HTML Brief + ADR) |
| **Hard critic** | None (`critic` skipped; reviewer checks diff at build) | 1 pass at Architect before Clarify (respecting `rigor` + Reachability Rule) | Pass at Architect + after owner answers change decisions |
| **Max plan size** | Up to 3 tasks | Up to 8 tasks | Uncapped |
| **ADR** | None | Only if a decision is expensive to reverse | Required (`docs/ADR/`) |

**Important change from legacy flow:** Routine Laravel/backend queues, controllers, or request-scoped state do **NOT** trigger `high` automatically under `pragmatic` rigor. Only genuine tripwires (external breaking contract, destructive migration, auth/security, money, irreversible rollout) require `high`.

**Floor rule:** If the owner explicitly sets a level (`/spec "..." light`), non-owner actors may raise it only when a genuine tripwire fires, and only the owner can lower an owner-set level.

---

## 2. Rigor Slider (`pragmatic` | `standard` | `strict`)

| Rigor | Critic & Reviewer focus |
|---|---|
| `pragmatic` (default) | Focuses on goal alignment, Code Shape (no God-services), real bugs, and **proven reachable** failure modes from an actual entry point. Ignores hypothetical/theoretical edge cases blocked upstream. |
| `standard` | Checks normal validation/error boundaries, retries, and concurrency where an endpoint or job can realistically be triggered twice. Still bound by the Reachability Rule. |
| `strict` | Full defensive check (idempotency, races, partial failures, rollback, adversarial payloads) for payments, auth, or data migrations. |

---

## 3. Build Mode (`step-by-step` | `autopilot`)

- **`step-by-step` (default):** Ideal for brownfield codebases. Developer completes 1 step (1–2 classes + proof test), runs single test + linter, and pauses with a concise **Owner Code Checkpoint** before starting the next step.
- **`autopilot`:** Developer completes all steps autonomously, runs the fresh reviewer cycle (`snap` full diff → delta reviews), and stops before push/deploy unless `config.json` allows it.

---

## 4. Provider-Agnostic Model Routing (`references/models.json`)

Never hardcode model names inside prompts or skills. Always resolve the current role via:

```bash
eval "$(resolve_model <role> auto "$LEVEL" env)"
```

### Role → Tier Defaults

| Role | `light` | `medium` | `high` | Retry (`retry2`) |
|---|---|---|---|---|
| `analyst` | `fast` (skipped via planner) | `fast` | `balanced` | — |
| `researcher` | `fast` | `fast` | `fast` | — |
| `html_brief` | `fast` | `fast` | `fast` | — |
| `architect` | `balanced` | `balanced` | `strong` | — |
| `critic` | `skip` | `balanced` | `strong` | — |
| `developer` | `balanced` | `balanced` | `strong` | `max` |
| `reviewer` | `balanced` | `strong` | `strong` | — |
| `qa` | `fast` | `fast` | `balanced` | — |
| `postmortem` | `fast` | `fast` | `fast` | — |

Precedence: `.spec-flow/config.json` (`modelsOverride`) > `~/.config/spec-flow/models.json` > `references/models.json`.
