package main

import (
	"bytes"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestDefaultWorkflowLints(t *testing.T) {
	wf, err := parseWorkflow(defaultWorkflow, "built-in")
	if err != nil {
		t.Fatal(err)
	}
	if p := wf.Lint(); len(p) > 0 {
		t.Fatalf("built-in workflow has problems:\n%s", strings.Join(p, "\n"))
	}
}

func TestLintCatchesBrokenWorkflows(t *testing.T) {
	cases := map[string]string{
		"unknown check":   "check: nope",
		"missing arg":     "check: section_filled\n        file: spec",
		"bad file":        "check: section_filled\n        file: notes\n        section: X",
		"bad when key":    "check: tasks_done\n        when: { colour: red }",
		"approval nogate": "check: approval",
	}
	for name, req := range cases {
		y := "version: 1\nstates:\n  - name: new\n  - name: closed\ntransitions:\n  - from: new\n    to: closed\n    requires:\n      - " + req + "\n"
		wf, err := parseWorkflow([]byte(y), name)
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if len(wf.Lint()) == 0 {
			t.Errorf("%s: lint found nothing", name)
		}
	}
	if _, err := parseWorkflow([]byte("version: 1\nstatez: []\n"), "typo"); err == nil {
		t.Error("an unknown top-level key must fail to load")
	}
	wf, _ := parseWorkflow([]byte("version: 1\nstates:\n  - name: new\n  - name: closed\n  - name: orphan\ntransitions:\n  - from: new\n    to: closed\n"), "orphan")
	if !strings.Contains(strings.Join(wf.Lint(), "\n"), `"orphan": no transition leads to it`) {
		t.Error("an unreachable state must be reported")
	}
}

func TestStateMapping(t *testing.T) {
	for _, c := range []struct{ step, status, state string }{
		{"analyst", "todo", "new"},
		{"developer", "doing", "developer"},
		{"qa", "blocked", "qa"},
		{"done", "doing", "done"},
		{"done", "done", "closed"},
	} {
		if got, _ := stateOf(c.step, c.status); got != c.state {
			t.Errorf("%s/%s: got %s want %s", c.step, c.status, got, c.state)
		}
	}
	for _, s := range []string{"analyst", "qa", "done", "closed"} {
		step, status := stepStatus(s)
		if got, _ := stateOf(step, status); got != s {
			t.Errorf("round trip %s → %s/%s → %s", s, step, status, got)
		}
	}
}

func TestFrontmatterAndSections(t *testing.T) {
	text := "---\nid: X-1\nstep: analyst\nbranch: main\n---\n# X\n\n## Goal Anchor\n- **Gotowe:**\n  - [ ] AC1 — retried\n  - [x] AC2: logged\n\n## Plan\n\n## Log\n"
	text = updateFrontmatter(text, "step", "qa")
	text = updateFrontmatter(text, "level", "high")
	fm, _ := splitFrontmatter(text)
	if fm["step"] != "qa" || fm["level"] != "high" {
		t.Fatalf("frontmatter not updated: %v", fm)
	}
	if !strings.Contains(text, "level: high\nbranch: main") {
		t.Error("a new key goes before branch:")
	}
	if body, ok := section(text, "Plan"); !ok || strings.TrimSpace(body) != "" {
		t.Errorf("Plan section: %q %v", body, ok)
	}
	if _, ok := section(text, "Shipped"); ok {
		t.Error("a missing section must not be found")
	}
	out := appendToSection(text, "Shipped", "done")
	if body, _ := section(out, "Shipped"); strings.TrimSpace(body) != "done" {
		t.Errorf("appendToSection created %q", body)
	}
	if appendToSection(out, "Shipped", "done") != out {
		t.Error("appendToSection must add a body only once")
	}

	dir := t.TempDir()
	spec := filepath.Join(dir, "spec.md")
	os.WriteFile(spec, []byte(text), 0o644)
	tk := &Ticket{Spec: spec, Dir: dir}
	acs := tk.Criteria()
	if len(acs) != 2 || acs[0].ID != "AC1" || acs[0].Text != "retried" || !acs[1].Checked || acs[1].Text != "logged" {
		t.Fatalf("criteria: %+v", acs)
	}
	if err := tk.TickCriteria(map[string]bool{"AC1": true}); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(tk.Text(), "  - [x] AC1 — retried") {
		t.Errorf("AC1 not ticked:\n%s", tk.Text())
	}
}

func TestWhenMatches(t *testing.T) {
	s := map[string]string{"level": "medium", "buildMode": "step-by-step"}
	if !whenMatches(map[string]any{"buildMode": "step-by-step"}, s) {
		t.Error("scalar match")
	}
	if !whenMatches(map[string]any{"level": []any{"medium", "high"}}, s) {
		t.Error("list match")
	}
	if whenMatches(map[string]any{"level": []any{"light"}}, s) {
		t.Error("list mismatch")
	}
}

func TestMatchTest(t *testing.T) {
	states := map[string]TestState{
		"tests.test_feature::test_retry": {Status: "pass"},
		"tests.test_other::test_retry":   {Status: "pass"},
		"tests.test_feature::test_log":   {Status: "fail"},
	}
	if id, err := matchTest(states, "test_log"); err != nil || id != "tests.test_feature::test_log" {
		t.Errorf("suffix: %q %v", id, err)
	}
	if _, err := matchTest(states, "test_retry"); err == nil || !strings.Contains(err.Error(), "several") {
		t.Errorf("ambiguous suffix must fail: %v", err)
	}
	if _, err := matchTest(states, "nope"); err == nil {
		t.Error("unknown test must fail")
	}
	states["tests.test_ship::test_refuses[pending]"] = TestState{Status: "pass", Tree: "A"}
	states["tests.test_ship::test_refuses[paid]"] = TestState{Status: "fail", Tree: "A"}
	if id, err := matchTest(states, "test_refuses"); err != nil || id != "tests.test_ship::test_refuses" {
		t.Errorf("parametrized base name: %q %v", id, err)
	}
	if n := len(casesOf(states, "tests.test_ship::test_refuses")); n != 2 {
		t.Errorf("a base name covers every case, got %d", n)
	}
}

func TestVersionLess(t *testing.T) {
	if !versionLess("2.3.0", "2.4.0") || versionLess("2.4.0", "2.4.0") || versionLess("2.10.0", "2.4.0") || !versionLess("", "2.4.0") {
		t.Error("versionLess")
	}
}

// A ticket in a throwaway repo, moved only through the engine.
func TestAdvanceGuardsAndRecords(t *testing.T) {
	if _, err := exec.LookPath("git"); err != nil {
		t.Skip("git not available")
	}
	repo := t.TempDir()
	run := func(args ...string) {
		cmd := exec.Command("git", append([]string{"-C", repo}, args...)...)
		if out, err := cmd.CombinedOutput(); err != nil {
			t.Fatalf("git %v: %s", args, out)
		}
	}
	run("init", "-q")
	os.WriteFile(filepath.Join(repo, ".gitignore"), []byte(".spec-flow/\n"), 0o644)
	run("add", ".")
	run("-c", "user.email=t@e.x", "-c", "user.name=T", "commit", "-qm", "init")

	spec := filepath.Join(repo, ".spec-flow", "tickets", "T-1-x", "spec.md")
	os.MkdirAll(filepath.Join(filepath.Dir(spec), "notes"), 0o755)
	os.WriteFile(filepath.Join(repo, ".spec-flow", "config.json"), []byte(`{"commands":{"verify":"true"}}`), 0o644)
	os.WriteFile(spec, []byte("---\nid: T-1\ntitle: X\nstep: analyst\nstatus: todo\nbuildMode: autopilot\nflowVersion: 2.4.0\nbranch: main\n---\n\n## Goal Anchor\n- **Cel:** (do doprecyzowania)\n\n## Plan\n\n## Log\n"), 0o644)
	t.Setenv("SPEC_FLOW_SCRIPT", "")
	t.Setenv("SPEC_FLOW_NO_BOARD", "1")

	w, err := openWorkspace(repo)
	if err != nil {
		t.Fatal(err)
	}
	w.FlowScript = ""
	w.Now = func() time.Time { return time.Date(2026, 12, 11, 9, 0, 0, 0, time.UTC) }
	wf, _ := parseWorkflow(defaultWorkflow, "built-in")
	tk, err := w.ResolveTicket("T-1", "")
	if err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	en := &Engine{W: w, WF: wf, T: tk, Out: &out}
	refused := func(err error) bool { var r errRefused; return errors.As(err, &r) }

	if err := en.Advance("qa", AdvanceOpts{Quiet: true}); !refused(err) {
		t.Fatalf("new → qa must be refused, got %v", err)
	}
	if err := en.Advance("analyst", AdvanceOpts{Quiet: true}); err != nil {
		t.Fatal(err)
	}
	out.Reset()
	if err := en.Advance("researcher", AdvanceOpts{Quiet: true}); !refused(err) {
		t.Fatalf("analyst → researcher with a placeholder anchor must be refused, got %v", err)
	}
	if !strings.Contains(out.String(), "Fix:") || !strings.Contains(out.String(), "Nothing moved") {
		t.Errorf("a refusal must name fixes:\n%s", out.String())
	}
	if st, _ := tk.State(); st != "analyst" {
		t.Fatalf("a refused move changed the state to %s", st)
	}

	// The state changed by hand: the engine refuses until it is adopted.
	os.WriteFile(spec, []byte(updateFrontmatter(tk.Text(), "step", "qa")), 0o644)
	if err := en.Advance("done", AdvanceOpts{Quiet: true}); !refused(err) {
		t.Fatalf("drift must be refused, got %v", err)
	}
	if err := en.Adopt("owner moved it"); err != nil {
		t.Fatal(err)
	}
	if sync, _ := tk.Sync(); sync != "ok" {
		t.Fatalf("after adopt the engine must be in sync, got %s", sync)
	}

	// Back without a reason is refused; with one it moves and is logged.
	if err := en.Advance("developer", AdvanceOpts{Quiet: true}); !refused(err) {
		t.Fatalf("back without reason must be refused, got %v", err)
	}
	if err := en.Advance("developer", AdvanceOpts{Quiet: true, Reason: "gate red"}); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(tk.Text(), "qa → developer (back: gate red)") {
		t.Error("the back move must be in the spec log")
	}

	// Block and resume.
	if err := en.Block("waiting on the owner"); err != nil {
		t.Fatal(err)
	}
	if _, st := tk.State(); st != "blocked" {
		t.Fatalf("block: status %s", st)
	}
	if err := en.Advance("developer", AdvanceOpts{Quiet: true}); err != nil {
		t.Fatal(err)
	}
	if _, st := tk.State(); st != "doing" {
		t.Fatalf("resume: status %s", st)
	}

	moves := tk.Moves()
	var types []string
	for _, m := range moves {
		types = append(types, m.Type)
	}
	if got := strings.Join(types, ","); got != "adopt,advance,adopt,back,block,resume" {
		t.Errorf("recorded moves: %s", got)
	}
}
