# Workflow Engine (`specflow`)

A ticket moves only through `advance <state>`. The `specflow` binary (Go, shipped in the skill's `bin/`) reads the workflow, runs the transition's checks against files, git and test telemetry, and moves the ticket only when all of them pass. When one fails, nothing changes: the agent gets each failure with the command that fixes it. After a move it prints the brief for the new state. The agent's word is never the evidence.

```text
new ──► analyst ──► researcher ──► architect ──► developer ──► qa ──► done ──► closed
  └──────────────(light)──────────► architect          ▲          │
  └──────────────(fix, Plan + AC)──────────────► developer ◄─back─┘  (any earlier state, --reason)
```

## Moving

| Call | What happens |
|---|---|
| `advance <state>` | Runs the `requires` of the declared transition. All pass → `spec.md` step/status, log line, `summary.md`, board, `transitions.jsonl`, then the brief of the new state. One fails → exit 1, `✗ <check>: <what is wrong>` + `Fix:` lines + the transition's `on_fail`, **nothing moved**. |
| `advance <state> --dry-run` | Same checks, no move: what is still missing. |
| `advance <current state>` | Starts or resumes work there (todo/blocked → doing), no checks. |
| `advance <earlier state> --reason "<why>"` | Going back (gate red, design wrong) is always allowed, never without a reason; the next actor sees it. |
| `spec_block "<why>"` | Parks the ticket at its state for the owner. |
| `spec_status` | State, owner approvals, and every next move with each check's result. |
| `spec_prompt` | The brief for the current state, for a resumed session. |
| `spec_adopt --reason "<why>"` | The state was changed outside the engine (a raw `bump`, a hand edit): `advance` refuses until the owner agrees and this records why. |

`bump` still writes the state, without checks, and warns. Actors never call it.

## Evidence the engine trusts

- **Owner approvals** — `approve <gate> "<the owner's words>"` appends to `approvals.jsonl` with the tree it was given on. The words are required: record what the owner said in chat, never approve for them. Gates in the built-in workflow: `T<n>` (step-by-step checkpoint for a task), `AC<n>` (the owner checked a criterion no test can show), `tests` (the owner accepts the gate without a green verify run), `gate:<place>` (an `ownerStart` gate place was run), `entry-light` (start a medium/high ticket at the architect). `approve <gate> --revoke` withdraws one.
- **Lint** — `lint_green` runs `commands.lint` on the tree as it is, on `developer → qa` and `qa → done`; a repo without a linter passes.
- **Test runs** — `run_tests` records every run in `telemetry/runs.jsonl` (kind, tree, exit code). `tests_green` passes only when the last `verify` run is on the **current** tree (`snap`) and exited 0: change one file after the run and the gate is red again.
- **Acceptance criteria** — the analyst writes them as lines under `**Gotowe:**`:
  ```markdown
  - **Gotowe:**
    - [ ] AC1 — a failed webhook is retried up to 3 times
    - [ ] AC2 — the third failure is visible in the log
  ```
  `prove AC1 <test id>` links a criterion to the test that shows it (ids as `test-state.json` knows them; a unique suffix like `test_retry` is enough; a parametrized test is linked by its base name and every case must pass). `criteria_proven` passes when every AC has a linked test that passed on the current tree, or an `AC<n>` owner approval. The engine ticks the boxes on `qa → done`; ticking them by hand proves nothing. `prove` with no arguments lists every criterion and its proof.
- **Tasks and the ledger** — task files (`status:`, `waits:`) and `decisions.jsonl`, as the scripts write them.

Tickets opened before 2.4.0 without AC lines pass `criteria_proven` (legacy). Their first `advance` adopts the current state.

## The workflow file

The built-in contract is `specflow workflow show`. To change it for one repo: `specflow workflow init` (writes `.spec-flow/workflow.yaml`), edit, `specflow workflow lint`. The repo file replaces the built-in one; an invalid file stops every move until it lints.

```yaml
version: 1
states:
  - name: developer
    command: /spec-developer
    prompt: |            # printed when a ticket enters the state
      Build one ready task at a time …
back:
  requires_reason: true
transitions:
  - from: developer
    to: qa
    requires:
      - check: tasks_done
      - check: tasks_approved
        when: { buildMode: step-by-step }     # level / rigor / buildMode / mode
      - check: flow
        run: rules_check                      # any flow.sh function
    will:
      - action: inject_prompt
        prompt: Remind the owner about the migration.
    on_fail: |
      QA starts only when every task is done and the owner saw each step.
```

Checks (`specflow workflow checks`): `section_filled` (file `spec|summary|note:<actor>`, section), `acceptance_criteria`, `tasks_exist`, `tasks_done`, `tasks_approved`, `questions_tracked`, `no_open_questions`, `brief_answered`, `tests_green`, `lint_green`, `criteria_proven`, `owner_gates`, `approval` (gate), `flow` (run), `command` (run). Any check takes `when:` and `or_approval: <gate>`: an owner approval that stands in for it, shown as `waived` in the output and in `transitions.jsonl`.

Actions in `will`: `tick_criteria`, `inject_prompt` (prompt), `append_section` (file, section, body; added once).

## Files

| File | Written by | Holds |
|---|---|---|
| `tickets/<ID>/transitions.jsonl` | `advance`, `spec_block`, `spec_adopt` | Every move: from, to, step/status, reason, checks passed, checks waived |
| `tickets/<ID>/approvals.jsonl` | `approve` | Gate, the owner's words, time, tree |
| `tickets/<ID>/proofs.jsonl` | `prove` | AC → test links |
| `telemetry/runs.jsonl` | `run_tests` | kind, tree, exit code, ticket |
| `.spec-flow/workflow.yaml` | owner (optional) | The repo's own contract |

The binary also runs without `flow.sh`: `specflow --repo . --id CP-12 status`. It finds `flow.sh` for `flow` checks through `$SPEC_FLOW_SCRIPT`, the skill it ships in, or `~/.agents/skills/spec-flow`.
