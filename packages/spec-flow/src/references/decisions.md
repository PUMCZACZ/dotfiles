# Decision Ledger & Test Telemetry

Two append-only logs that let agents work longer without the owner and still put the right things in front of the owner.

| Log | Path | Holds |
|---|---|---|
| Decision ledger | `.spec-flow/decisions.jsonl` (or `paths.decisions`) | Every product/architecture choice with a `D-n` id, open questions, cites, refutes |
| Test telemetry | `.spec-flow/telemetry/test-catches.jsonl` | Which tests stopped an agent's change (catch) and which are flaky |

Both are JSON Lines events (`scripts/decisions.py`, `scripts/test_catches.py`): parallel agents append, nobody rewrites. Set `paths.decisions` to a tracked path (e.g. `docs/decisions.jsonl`) to share the ledger with the team.

## Ledger Before Asking

Before any actor asks the owner anything (chat question, `ask_user`, a decision card in `brief.json`):

1. `decision_find <key words> [--path <file the choice affects>]`.
2. **Answer found (`decided`):** use it, name its id (`#D-7`) where it is applied, and do not ask. If it is from an agent (not `owner`), still use it: the review queue is how the owner gets to it.
3. **Open question found:** do not ask again. Work on what does not depend on it; the steps that do wait.
4. **No answer:** in `step-by-step`, ask as usual. In `autopilot` or `subagents`, run `decision_ask "<question>" "<option A>" "<option B>"`, mark the dependent steps `waits #D-n`, and continue with the rest. Stop only when nothing left is independent.
5. **Answer settled** (owner reply, `brief.html` answers, or a routine default the architect chose): record it. Owner picks: `decision_add "<question>" "<pick>" "<why>" owner <scope globs>` (or `decision_answer D-n "<pick>"` for an open one). Default assumptions an agent made: `decision_add ... agent <scope globs>`.

A decision is a **choice between reasonable options**. Facts from the code (`path:line`) and repo rules (`.spec-flow/rules/`) are not decisions: rules are enforced, decisions are cited.

## Cite, Refute, Supersede

- **Cite:** every step in `## Plan` names the decisions it relies on: `- [ ] Step 2 — RetryPolicy value object (#D-3, #D-7)`. The developer runs `decision_cite "step 2" D-3 D-7` when the step lands.
- **Refute:** when a critic, reviewer or QA finds that a decision itself caused the defect (not the code that applied it), run `decision_refute D-n "<what broke: failing test or path:line>"`. One refute outweighs three cites.
- **Supersede:** when the owner replaces a decision, add the new one and `decision_supersede D-old D-new`. Citing a superseded decision fails, so stale plans surface.

## Owner Review Queue

`decision_review` prints what deserves the owner's attention, most urgent first:

1. **Open:** questions agents could not answer (most cited first: they block the most work).
2. **Refuted:** decisions agents found wrong.
3. **Relied on:** agent-made decisions that other steps and tickets cite, ordered by distinct tickets, then cites. The more work stands on an unreviewed agent choice, the higher it climbs.

The owner answers (`decision_answer`), confirms (`decision_confirm D-n`: drops it from the queue and clears refutes) or replaces (`decision_add` + `decision_supersede`). Owner decisions never enter the queue unless refuted.

## Test Telemetry

Agents never declare catches: `run_tests` measures them. It snapshots the working tree (`snap`), runs the test command with a JUnit report and compares each test's result with its last known one (`.spec-flow/telemetry/test-state.json`).

| What git and the report show | Recorded as |
|---|---|
| Test existed before (passed in an earlier run, or its name is in its file at HEAD), failed on tree A, passes on tree B, and A..B does not touch its file | **catch**: the code was fixed |
| Same, but A..B touches the test's file | **rewritten**: logged, never ranked |
| Result changed while the tree did not | **flaky** (once per test and tree) |
| Test is new (not at HEAD, never passed) and goes red → green | nothing: a proof test doing its job |
| Most previously passing tests fail in one run | **env**: nothing else recorded, state untouched |
| Test file cannot be located | nothing: unverifiable |

### Setup

The test commands must write JUnit. Put `{junit}` where the report path goes and `run_tests` fills in a temporary file:

```json
"commands": {
  "singleTest": "php artisan test --log-junit {junit} --filter=",
  "verify": "pytest --junitxml={junit}"
}
```

Runners that write a fixed path instead: set `commands.junitReport` (repo-relative). Common flags: PHPUnit/Pest `--log-junit`, pytest `--junitxml`, Jest `--reporters=jest-junit` (`JEST_JUNIT_OUTPUT_FILE={junit}`), Vitest `--reporter=junit --outputFile={junit}`, Go `gotestsum --junitfile {junit}`, Swift `swift test --xunit-output {junit}`. Without a report `run_tests` still runs the tests and returns their exit code; it only records nothing.

### Use

- `run_tests single <filter>` and `run_tests verify` **replace** calling `commands.singleTest` / `commands.verify` directly, in every actor. Run `run_tests verify` once before the first task: it gives every existing test a baseline.
- `test_rank` lists tests by catches minus two per flaky mark, then by distinct tickets. Top tests really guard behaviour: run them first in checks, never delete or weaken them without the owner, give the reviewer their names. Flaky tests with no catches are candidates for the owner to fix or remove.
- `test_catch <step> <test>` / `test_flaky <test>` remain for runs outside `run_tests` (CI logs, a manual run). They are marked `manual` in the log.
- Set `paths.telemetry` to a tracked directory to share telemetry across machines or feed it from CI.
