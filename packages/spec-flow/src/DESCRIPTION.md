# Spec Flow — Local-First, Visual & Provider-Agnostic

`SKILL.md` is the contract. This page explains the design in one read.

## Why This Design

1. **Goal clarity before code:** Every spec pins a **Goal Anchor** (purpose, observable Done criteria, explicit Out of scope) so neither the agent nor the owner loses the plot mid-task.
2. **Visual decisions in HTML:** Instead of 30 dry terminal questions, the Architect generates a structured `brief.json`, rendered via `render_brief.py` into a self-contained `brief.html` that auto-opens in the browser with Before → After flows, a class-by-class **Code Shape**, interactive decision cards, and one-click clipboard export back to the agent.
3. **Zero Obsidian, zero repo clutter:** All working artifacts (`config.json`, `board.md`, ticket notes, `brief.html`) live in `<repo>/.spec-flow/`, excluded automatically via `.git/info/exclude`. Only source code, tests, and real ADRs (`docs/ADR/`) enter Git.
4. **Model routing by capability tier:** Fast/cheap models (`flash`, `haiku`) handle code search, call-path mapping, HTML brief rendering, QA runs, and post-mortems. Strong models (`pro`, `opus`) are reserved for high-stakes architecture, full code reviews, and second-retry fixes (`references/models.json`).
5. **Pragmatic reachability over paranoia:** With default `rigor: pragmatic`, critics cannot invent unreachable edge cases (e.g., deadlocks or malformed inputs blocked upstream by middleware/FormRequests). They must trace a concrete path from the entry point.
6. **Brownfield safety (`step-by-step` default):** On legacy codebases, agents default to implementing 1 small step (1–2 cohesive single-responsibility classes) and pausing for an **Owner Code Checkpoint**, preventing runaway God-services while letting you switch to `autopilot` anytime.
