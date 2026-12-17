package main

import (
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
)

// Result of one check: what was found and, when it failed, the commands that fix it.
type Result struct {
	Check  Check
	OK     bool
	Waived string // the approval that stood in for a failed check
	Detail string
	Fix    []string
}

type checkSpec struct {
	Args []string
	Help string
	Run  func(e *Eval, c Check) Result
}

// Eval caches what several checks read (the tree, tasks, the ledger) for one transition.
type Eval struct {
	T         *Ticket
	tree      string
	treeErr   error
	treeReady bool
}

func (e *Eval) Tree() (string, error) {
	if !e.treeReady {
		e.tree, e.treeErr = snapTree(e.T.W.Repo)
		e.treeReady = true
	}
	return e.tree, e.treeErr
}

var checkSpecs map[string]checkSpec

func init() {
	checkSpecs = map[string]checkSpec{
		"section_filled":      {Args: []string{"file", "section"}, Help: "a section has text and no placeholder", Run: checkSectionFilled},
		"acceptance_criteria": {Help: "## Goal Anchor lists AC lines", Run: checkAcceptanceCriteria},
		"tasks_exist":         {Help: "at least one task file", Run: checkTasksExist},
		"tasks_done":          {Help: "every task done", Run: checkTasksDone},
		"tasks_approved":      {Help: "every done task approved by the owner", Run: checkTasksApproved},
		"questions_tracked":   {Help: "open questions are waits of a task", Run: checkQuestionsTracked},
		"no_open_questions":   {Help: "no open question for this ticket", Run: checkNoOpenQuestions},
		"brief_answered":      {Help: "brief decision cards answered and recorded", Run: checkBriefAnswered},
		"tests_green":         {Help: "last verify run green on the current tree", Run: checkTestsGreen},
		"lint_green":          {Help: "commands.lint exits 0 now (passes when no lint is configured)", Run: checkLintGreen},
		"criteria_proven":     {Help: "every AC has a passing proof on the current tree", Run: checkCriteriaProven},
		"owner_gates":         {Help: "owner-run gate places approved", Run: checkOwnerGates},
		"approval":            {Args: []string{"gate"}, Help: "an owner approval exists", Run: checkApproval},
		"flow":                {Args: []string{"run"}, Help: "a flow.sh function exits 0", Run: checkFlow},
		"command":             {Args: []string{"run"}, Help: "a shell command exits 0", Run: checkCommand},
	}
}

func (e *Eval) Run(c Check) Result {
	spec, ok := checkSpecs[c.Check]
	if !ok {
		return Result{Check: c, Detail: "unknown check " + c.Check}
	}
	r := spec.Run(e, c)
	r.Check = c
	if !r.OK && c.OrApproval != "" {
		if a, ok := e.T.Approvals()[c.OrApproval]; ok {
			r.OK, r.Waived = true, fmt.Sprintf("%s (owner, %s: %q)", c.OrApproval, a.At, a.Words)
		} else {
			r.Fix = append(r.Fix, fmt.Sprintf(`or, only if the owner accepts it as is: approve %s "<the owner's words>"`, c.OrApproval))
		}
	}
	return r
}

func pass(detail string) Result { return Result{OK: true, Detail: detail} }

func fail(detail string, fix ...string) Result { return Result{Detail: detail, Fix: fix} }

// --- the checks -----------------------------------------------------------------------

func checkSectionFilled(e *Eval, c Check) Result {
	path := e.T.File(c.File)
	data, err := os.ReadFile(path)
	if err != nil {
		return fail(fmt.Sprintf("%s does not exist", rel(e, path)), openFix(c.File))
	}
	body, ok := section(string(data), c.Section)
	switch {
	case !ok:
		return fail(fmt.Sprintf("%s has no ## %s", rel(e, path), c.Section),
			fmt.Sprintf("add a ## %s section to %s and write it", c.Section, rel(e, path)))
	case strings.TrimSpace(stripComments(body)) == "":
		return fail(fmt.Sprintf("## %s in %s is empty", c.Section, rel(e, path)),
			fmt.Sprintf(`set_section "%s" "%s" <file with the text>`, path, c.Section))
	case strings.Contains(body, placeholder):
		return fail(fmt.Sprintf("## %s in %s still says %s", c.Section, rel(e, path), placeholder),
			"replace every placeholder with the real text")
	}
	return pass("")
}

func openFix(file string) string {
	if strings.HasPrefix(file, "note:") {
		actor := strings.TrimPrefix(file, "note:")
		return fmt.Sprintf(`open_note %s <hard|balanced|none> "<title>" and write it`, actor)
	}
	return "the ticket is missing a file: check $TDIR"
}

func stripComments(s string) string {
	for {
		i := strings.Index(s, "<!--")
		if i < 0 {
			return s
		}
		j := strings.Index(s[i:], "-->")
		if j < 0 {
			return s[:i]
		}
		s = s[:i] + s[i+j+3:]
	}
}

func checkAcceptanceCriteria(e *Eval, _ Check) Result {
	if acs := e.T.Criteria(); len(acs) > 0 {
		ids := make([]string, len(acs))
		for i, a := range acs {
			ids[i] = a.ID
		}
		return pass(strings.Join(ids, ", "))
	}
	return fail("## Goal Anchor has no acceptance criteria",
		`under **Gotowe:** write one line per observable behaviour: "  - [ ] AC1 — <what a user or a test sees>"`)
}

func checkTasksExist(e *Eval, _ Check) Result {
	if n := len(e.T.Tasks()); n > 0 {
		return pass(fmt.Sprintf("%d tasks", n))
	}
	return fail("no task files in tasks/",
		`task_add "<title>" <S|M|L|XL> --proof <test> -- <files...> for every step, then task_lint`)
}

func checkTasksDone(e *Eval, _ Check) Result {
	tasks := e.T.Tasks()
	if len(tasks) == 0 {
		plan, _ := section(e.T.Text(), "Plan")
		var open []string
		for _, l := range strings.Split(plan, "\n") {
			if strings.HasPrefix(strings.TrimSpace(l), "- [ ]") {
				open = append(open, strings.TrimSpace(strings.TrimPrefix(strings.TrimSpace(l), "- [ ]")))
			}
		}
		if len(open) > 0 {
			return fail("unticked steps in ## Plan: "+strings.Join(open, "; "), "finish them and tick them in ## Plan")
		}
		return pass("no tasks; ## Plan has no open step")
	}
	var open []string
	for _, t := range tasks {
		if t.Status != "done" {
			open = append(open, fmt.Sprintf("%s is %s", t.ID, t.Status))
		}
	}
	if len(open) > 0 {
		return fail(strings.Join(open, ", "),
			"task_ready, then build it: task_set T<n> doing … task_set T<n> done \"<one line>\"",
			`a task only the owner can unblock: task_set T<n> blocked "<why>", then ask the owner`)
	}
	return pass(fmt.Sprintf("%d/%d done", len(tasks), len(tasks)))
}

func checkTasksApproved(e *Eval, _ Check) Result {
	approvals := e.T.Approvals()
	var missing []string
	for _, t := range e.T.Tasks() {
		if t.Status == "done" {
			if _, ok := approvals[t.ID]; !ok {
				missing = append(missing, t.ID)
			}
		}
	}
	if len(missing) == 0 {
		return pass("")
	}
	return fail("no owner checkpoint recorded for "+strings.Join(missing, ", "),
		"show the Owner Code Checkpoint for each; after the owner says go on:",
		fmt.Sprintf(`approve %s "<the owner's words>"`, missing[0]))
}

func checkQuestionsTracked(e *Eval, _ Check) Result {
	open := e.T.W.OpenQuestions(e.T.ID())
	waited := map[string]bool{}
	for _, t := range e.T.Tasks() {
		for _, w := range t.Waits {
			waited[w] = true
		}
	}
	var loose []string
	for id, d := range open {
		if !waited[id] {
			loose = append(loose, fmt.Sprintf("%s %q", id, d.Question))
		}
	}
	sort.Strings(loose)
	if len(loose) == 0 {
		return pass(fmt.Sprintf("%d open, all parked on tasks", len(open)))
	}
	return fail("open questions no task waits for: "+strings.Join(loose, "; "),
		"get the owner's answer (decision_answer D-n \"<pick>\"), or",
		"add it to the task that cannot start without it (waits: in the task file, then task_plan)")
}

func checkNoOpenQuestions(e *Eval, _ Check) Result {
	open := e.T.W.OpenQuestions(e.T.ID())
	if len(open) == 0 {
		return pass("")
	}
	var ids []string
	for id, d := range open {
		ids = append(ids, fmt.Sprintf("%s %q", id, d.Question))
	}
	sort.Strings(ids)
	return fail("open questions: "+strings.Join(ids, "; "),
		"ask the owner and record it: decision_answer D-n \"<pick>\" \"<why>\"")
}

func checkBriefAnswered(e *Eval, _ Check) Result {
	data, err := os.ReadFile(filepath.Join(e.T.Dir, "brief.json"))
	if err != nil {
		return pass("no brief")
	}
	var brief struct {
		Decisions []json.RawMessage `json:"decisions"`
	}
	if json.Unmarshal(data, &brief) != nil {
		return fail("brief.json is not valid JSON", "fix brief.json, then render_brief")
	}
	if len(brief.Decisions) == 0 {
		return pass("brief has no decision cards")
	}
	if fileExists(filepath.Join(e.T.Dir, "answers.md")) {
		return fail("the owner's answers are waiting in answers.md, not recorded yet",
			"record them (## Clarify, summary.md ## Decisions, decision_add/decision_answer), then brief_answers --consume")
	}
	if fileExists(filepath.Join(e.T.Dir, "answers.applied.md")) {
		return pass(fmt.Sprintf("%d decision cards answered", len(brief.Decisions)))
	}
	return fail(fmt.Sprintf("%d decision cards, no answers from the owner", len(brief.Decisions)),
		"render_brief, then brief_wait (Claude Code: run_in_background) and end the turn")
}

func checkTestsGreen(e *Eval, _ Check) Result {
	if e.T.W.CfgString("commands.verify", "") == "" {
		return fail("commands.verify is empty in .spec-flow/config.json",
			"set commands.verify (with {junit}) so the gate can be measured")
	}
	tree, err := e.Tree()
	if err != nil {
		return fail(err.Error())
	}
	run, ok := e.T.W.LastRun("verify")
	switch {
	case !ok:
		return fail("no recorded verify run", "run_tests verify")
	case run.Tree != tree:
		return fail(fmt.Sprintf("last verify ran on tree %s (%s); the tree is now %s", short(run.Tree), run.At, short(tree)),
			"run_tests verify")
	case run.RC != 0:
		return fail(fmt.Sprintf("last verify on this tree exited %d (%s)", run.RC, run.At),
			"fix what failed, then run_tests verify",
			`gate red: advance developer --reason "gate red: <what failed>"`)
	}
	return pass(fmt.Sprintf("verify exited 0 on tree %s (%s)", short(tree), run.At))
}

// checkLintGreen runs commands.lint on the working tree as it is now; a repo without a linter passes.
func checkLintGreen(e *Eval, _ Check) Result {
	lint := e.T.W.CfgString("commands.lint", "")
	if lint == "" {
		return pass("no commands.lint configured")
	}
	cmd := exec.Command("bash", "-c", lint)
	cmd.Dir = e.T.W.Repo
	out, err := cmd.CombinedOutput()
	if err == nil {
		return pass(lint)
	}
	return fail(fmt.Sprintf("`%s` failed:\n%s", lint, indent(tail(string(out), 12), "      ")),
		"fix every finding (the linter's own --fix first), then re-run "+"`"+lint+"`")
}

func checkCriteriaProven(e *Eval, _ Check) Result {
	acs := e.T.Criteria()
	if len(acs) == 0 {
		if versionLess(e.T.FM()["flowVersion"], "2.4.0") {
			return pass("ticket from before acceptance criteria (flowVersion " + e.T.FM()["flowVersion"] + ")")
		}
		return fail("## Goal Anchor has no acceptance criteria",
			`write "  - [ ] AC1 — <observable>" lines under **Gotowe:**`)
	}
	proven, problems := e.ProvenCriteria(acs)
	if len(problems) == 0 {
		return pass(fmt.Sprintf("%d/%d proven", len(proven), len(acs)))
	}
	return fail(strings.Join(problems, "; "),
		"link a test: prove AC<n> <test id> (ids as in run_tests output / test-state.json)",
		"then run_tests verify so it passes on this tree",
		`a criterion no test can show: the owner checks it, then approve AC<n> "<the owner's words>"`)
}

// ProvenCriteria returns the proven AC ids and, for the rest, why not.
func (e *Eval) ProvenCriteria(acs []Criterion) (map[string]bool, []string) {
	proofs := e.T.Proofs()
	approvals := e.T.Approvals()
	states := e.T.W.TestStates()
	tree, _ := e.Tree()
	proven := map[string]bool{}
	var problems []string
	for _, ac := range acs {
		if _, ok := approvals[ac.ID]; ok {
			proven[ac.ID] = true
			continue
		}
		links := proofs[ac.ID]
		if len(links) == 0 {
			problems = append(problems, ac.ID+": no proof linked")
			continue
		}
		var why []string
		for _, test := range links {
			runs := casesOf(states, test)
			failing, stale := 0, 0
			for _, st := range runs {
				switch {
				case st.Status != "pass":
					failing++
				case st.Tree != tree:
					stale++
				}
			}
			switch {
			case len(runs) == 0:
				why = append(why, test+" never ran")
			case failing > 0:
				why = append(why, fmt.Sprintf("%s is failing (%d of %d cases)", test, failing, len(runs)))
			case stale > 0:
				why = append(why, test+" passed on an older tree")
			default:
				proven[ac.ID] = true
			}
		}
		if !proven[ac.ID] {
			problems = append(problems, ac.ID+": "+strings.Join(why, ", "))
		}
	}
	return proven, problems
}

// casesOf returns the recorded results of a test: the id itself, or every parametrized case
// of it ("test_x" covers "test_x[pending]", "test_x[paid]" …).
func casesOf(states map[string]TestState, test string) []TestState {
	if st, ok := states[test]; ok {
		return []TestState{st}
	}
	var out []TestState
	for id, st := range states {
		if strings.HasPrefix(id, test+"[") {
			out = append(out, st)
		}
	}
	return out
}

func checkOwnerGates(e *Eval, _ Check) Result {
	places, _ := e.T.W.Cfg("gatePlaces").([]any)
	approvals := e.T.Approvals()
	var missing []string
	for _, p := range places {
		m, _ := p.(map[string]any)
		if owner, _ := m["ownerStart"].(bool); !owner {
			continue
		}
		name := fmt.Sprint(m["name"])
		if _, ok := approvals["gate:"+name]; !ok {
			missing = append(missing, name)
		}
	}
	if len(missing) == 0 {
		return pass("")
	}
	return fail("owner-run gates not confirmed: "+strings.Join(missing, ", "),
		"give the owner the exact steps; after they report the result:",
		fmt.Sprintf(`approve gate:%s "<the owner's words>"`, missing[0]))
}

func checkApproval(e *Eval, c Check) Result {
	if a, ok := e.T.Approvals()[c.Gate]; ok {
		return pass(fmt.Sprintf("%s: %q", a.At, a.Words))
	}
	return fail("no owner approval "+c.Gate,
		"ask the owner in chat and end the turn; after they agree:",
		fmt.Sprintf(`approve %s "<the owner's words>"`, c.Gate))
}

func checkFlow(e *Eval, c Check) Result {
	if e.T.W.FlowScript == "" {
		return fail("flow.sh not found (set SPEC_FLOW_SCRIPT)")
	}
	script := `. "$0" >/dev/null || exit 3
resolve_spec "$1" >/dev/null || exit 3
` + c.Run
	cmd := exec.Command("bash", "-c", script, e.T.W.FlowScript, e.T.ID())
	cmd.Dir = e.T.W.Repo
	cmd.Env = append(os.Environ(), "SPEC_NO_OPEN=1", "SPEC_FLOW_ENGINE=1")
	return commandResult(cmd, c.Run)
}

func checkCommand(e *Eval, c Check) Result {
	cmd := exec.Command("bash", "-c", c.Run)
	cmd.Dir = e.T.W.Repo
	return commandResult(cmd, c.Run)
}

func commandResult(cmd *exec.Cmd, run string) Result {
	out, err := cmd.CombinedOutput()
	if err == nil {
		return pass("")
	}
	return fail(fmt.Sprintf("`%s` failed:\n%s", run, indent(tail(string(out), 12), "      ")),
		fmt.Sprintf("fix what it reports, then re-run `%s`", run))
}

// --- small helpers ------------------------------------------------------------------

func rel(e *Eval, path string) string {
	if r, err := filepath.Rel(e.T.W.Repo, path); err == nil && !strings.HasPrefix(r, "..") {
		return r
	}
	return path
}

func fileExists(path string) bool {
	st, err := os.Stat(path)
	return err == nil && !st.IsDir()
}

func tail(s string, n int) string {
	lines := strings.Split(strings.TrimRight(s, "\n"), "\n")
	if len(lines) > n {
		lines = append([]string{"…"}, lines[len(lines)-n:]...)
	}
	return strings.Join(lines, "\n")
}

func indent(s, pre string) string {
	lines := strings.Split(s, "\n")
	for i := range lines {
		lines[i] = pre + lines[i]
	}
	return strings.Join(lines, "\n")
}

// versionLess compares MAJOR.MINOR.PATCH; an empty or unparsable version is older than anything.
func versionLess(a, b string) bool {
	pa, pb := semver(a), semver(b)
	if pa == nil {
		return true
	}
	for i := 0; i < 3; i++ {
		if pa[i] != pb[i] {
			return pa[i] < pb[i]
		}
	}
	return false
}

func semver(v string) []int {
	parts := strings.Split(strings.TrimSpace(v), ".")
	if len(parts) != 3 {
		return nil
	}
	out := make([]int, 3)
	for i, p := range parts {
		if _, err := fmt.Sscanf(p, "%d", &out[i]); err != nil {
			return nil
		}
	}
	return out
}
