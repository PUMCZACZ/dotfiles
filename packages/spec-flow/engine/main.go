// specflow is spec-flow's deterministic engine: tickets move only through the transitions the
// workflow declares, each guarded by checks that read files, git and telemetry, never the
// agent's word. flow.sh wraps it (advance, approve, prove, …); it also runs on its own.
package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"sort"
	"strconv"
	"strings"
)

var Version = "dev"

const usage = `specflow — spec-flow's transition engine

Usage: specflow [--repo DIR] [--id ID | --spec PATH] <command> [args]

Moving a ticket
  status                          state, owner approvals, what every next move still needs
  advance <state> [--dry-run] [--note TEXT] [--reason TEXT] [--quiet]
                                  move through the workflow; refused with fixes when a check fails;
                                  an earlier state needs --reason; the current state resumes it
  block <reason...>               park the ticket at its state until the owner unblocks it
  prompt                          the brief for the current state (what to do, anchor, rules, next move)
  adopt --reason TEXT             accept a state changed outside the engine (logged)

Evidence
  approve <gate> <owner's words...>   record what the owner said (T1, tests, gate:<place>, AC2, entry-light)
  approve <gate> --revoke             withdraw it
  prove [<AC> <test id...> | <AC> --clear]
                                  link an acceptance criterion to the tests that prove it; no args lists them
  record-run --kind verify|single --tree SHA --rc N   (run_tests calls this)
  tree                            the tree id the gates compare against (same as snap)

Workflow
  workflow show|lint|init|checks  print, validate, copy to .spec-flow/workflow.yaml, list checks
  version
`

func main() {
	err := run(os.Args[1:], os.Stdout, os.Stderr)
	var refused errRefused
	switch {
	case err == nil:
	case errors.As(err, &refused):
		os.Exit(1)
	default:
		fmt.Fprintln(os.Stderr, "specflow:", err)
		os.Exit(2)
	}
}

// args splits positionals from --flags; flags listed in withValue take the next argument.
type args struct {
	pos   []string
	flags map[string]string
}

func parse(in []string, withValue ...string) args {
	takes := map[string]bool{}
	for _, f := range withValue {
		takes[f] = true
	}
	a := args{flags: map[string]string{}}
	for i := 0; i < len(in); i++ {
		s := in[i]
		if s == "--" {
			a.pos = append(a.pos, in[i+1:]...)
			break
		}
		if !strings.HasPrefix(s, "--") || len(s) == 2 {
			a.pos = append(a.pos, s)
			continue
		}
		name, val, hasVal := strings.Cut(strings.TrimPrefix(s, "--"), "=")
		if takes[name] && !hasVal && i+1 < len(in) {
			i++
			val = in[i]
		}
		if !takes[name] && !hasVal {
			val = "true"
		}
		a.flags[name] = val
	}
	return a
}

func run(argv []string, out, errOut io.Writer) error {
	a := parse(argv, "repo", "id", "spec", "note", "reason", "kind", "tree", "rc", "ticket")
	if len(a.pos) == 0 || a.flags["help"] == "true" {
		fmt.Fprint(out, usage)
		return nil
	}
	cmd, rest := a.pos[0], a.pos[1:]

	switch cmd {
	case "version":
		fmt.Fprintln(out, Version)
		return nil
	case "help":
		fmt.Fprint(out, usage)
		return nil
	}

	w, err := openWorkspace(a.flags["repo"])
	if err != nil {
		if cmd == "workflow" {
			return workflowCmd(nil, rest, out)
		}
		return err
	}
	if cmd == "workflow" {
		return workflowCmd(w, rest, out)
	}
	if cmd == "tree" {
		tree, err := snapTree(w.Repo)
		if err != nil {
			return err
		}
		fmt.Fprintln(out, tree)
		return nil
	}
	if cmd == "record-run" {
		return recordRun(w, a)
	}

	wf, err := loadWorkflow(w.SpecDir)
	if err != nil {
		return err
	}
	t, err := w.ResolveTicket(a.flags["id"], a.flags["spec"])
	if err != nil {
		return err
	}
	en := &Engine{W: w, WF: wf, T: t, Out: out}

	switch cmd {
	case "status":
		en.Status()
		return nil
	case "prompt":
		state, _ := t.State()
		en.PrintPrompt(state, "")
		return nil
	case "advance":
		if len(rest) != 1 {
			return fmt.Errorf("advance <state> (states: %s)", en.stateNames())
		}
		return en.Advance(rest[0], AdvanceOpts{
			DryRun: a.flags["dry-run"] == "true",
			Reason: a.flags["reason"],
			Note:   a.flags["note"],
			Quiet:  a.flags["quiet"] == "true",
		})
	case "block":
		return en.Block(strings.Join(rest, " "))
	case "adopt":
		return en.Adopt(a.flags["reason"])
	case "approve":
		return approve(en, rest, a.flags["revoke"] == "true")
	case "prove":
		return prove(en, rest, a.flags["clear"] == "true")
	}
	return fmt.Errorf("unknown command %q (specflow help)", cmd)
}

func approve(en *Engine, rest []string, revoke bool) error {
	if len(rest) == 0 {
		return fmt.Errorf(`approve <gate> "<the owner's words>"`)
	}
	gate := rest[0]
	t := en.T
	if revoke {
		if err := appendJSONL(t.approvalsPath(), Approval{At: en.W.Stamp(), Gate: gate}); err != nil {
			return err
		}
		_ = t.AppendLog("approval revoked: " + gate)
		fmt.Fprintf(en.Out, "✓ %s: approval %s revoked\n", t.ID(), gate)
		return nil
	}
	words := strings.TrimSpace(strings.Join(rest[1:], " "))
	if words == "" {
		return fmt.Errorf("approve %s needs the owner's words: record what they said, never approve for them", gate)
	}
	tree, _ := snapTree(en.W.Repo)
	if err := appendJSONL(t.approvalsPath(), Approval{At: en.W.Stamp(), Gate: gate, Words: words, Tree: tree}); err != nil {
		return err
	}
	_ = t.AppendLog(fmt.Sprintf("owner approved %s: %q", gate, words))
	fmt.Fprintf(en.Out, "✓ %s: owner approval %s recorded (%q)\n", t.ID(), gate, words)
	return nil
}

func prove(en *Engine, rest []string, clear bool) error {
	t := en.T
	acs := t.Criteria()
	if len(rest) == 0 {
		ev := &Eval{T: t}
		proven, _ := ev.ProvenCriteria(acs)
		proofs := t.Proofs()
		approvals := t.Approvals()
		if len(acs) == 0 {
			fmt.Fprintln(en.Out, "no acceptance criteria in ## Goal Anchor")
		}
		for _, ac := range acs {
			links := strings.Join(proofs[ac.ID], ", ")
			if a, ok := approvals[ac.ID]; ok {
				links = strings.TrimPrefix(links+", owner: "+strconv.Quote(a.Words), ", ")
			}
			if links == "" {
				links = "no proof"
			}
			fmt.Fprintf(en.Out, "%s %s %s — %s\n", mark(proven[ac.ID]), ac.ID, ac.Text, links)
		}
		return nil
	}
	ac := rest[0]
	known := false
	for _, c := range acs {
		known = known || c.ID == ac
	}
	if !known {
		return fmt.Errorf("%s is not in ## Goal Anchor (write \"  - [ ] %s — <observable>\" under **Gotowe:**)", ac, ac)
	}
	if clear {
		if err := appendJSONL(t.proofsPath(), Proof{At: en.W.Stamp(), AC: ac}); err != nil {
			return err
		}
		fmt.Fprintf(en.Out, "✓ %s: proofs of %s cleared\n", t.ID(), ac)
		return nil
	}
	if len(rest) < 2 {
		return fmt.Errorf("prove %s <test id...>", ac)
	}
	states := en.W.TestStates()
	if len(states) == 0 {
		return fmt.Errorf("no test has been recorded yet: run_tests (with {junit} in the command) first, then link the ids it reports")
	}
	for _, raw := range rest[1:] {
		id, err := matchTest(states, raw)
		if err != nil {
			return err
		}
		if err := appendJSONL(t.proofsPath(), Proof{At: en.W.Stamp(), AC: ac, Test: id}); err != nil {
			return err
		}
		runs := casesOf(states, id)
		passed := 0
		for _, st := range runs {
			if st.Status == "pass" {
				passed++
			}
		}
		fmt.Fprintf(en.Out, "✓ %s: %s ← %s (%d/%d cases passing)\n", t.ID(), ac, id, passed, len(runs))
	}
	return nil
}

// matchTest accepts a full id or a unique suffix ("test_retries", "WebhookTest::test_retries").
// A parametrized test is linked by its base name and then covers every case.
func matchTest(states map[string]TestState, raw string) (string, error) {
	if _, ok := states[raw]; ok {
		return raw, nil
	}
	ids := map[string]bool{}
	for id := range states {
		ids[id] = true
		if i := strings.Index(id, "["); i > 0 {
			ids[id[:i]] = true
		}
	}
	if ids[raw] {
		return raw, nil
	}
	var hits, near []string
	for id := range ids {
		if strings.HasSuffix(id, "::"+raw) || strings.HasSuffix(id, "."+raw) || strings.HasSuffix(id, raw) && strings.Contains(raw, "::") {
			hits = append(hits, id)
		} else if strings.Contains(strings.ToLower(id), strings.ToLower(raw)) {
			near = append(near, id)
		}
	}
	sort.Strings(hits)
	sort.Strings(near)
	switch {
	case len(hits) == 1:
		return hits[0], nil
	case len(hits) > 1:
		return "", fmt.Errorf("%q matches several tests: %s", raw, strings.Join(hits, ", "))
	}
	if len(near) > 5 {
		near = near[:5]
	}
	msg := fmt.Sprintf("no recorded test %q", raw)
	if len(near) > 0 {
		msg += " (did you mean " + strings.Join(near, ", ") + "?)"
	}
	return "", errors.New(msg)
}

func recordRun(w *Workspace, a args) error {
	kind, tree := a.flags["kind"], a.flags["tree"]
	if kind != "verify" && kind != "single" {
		return fmt.Errorf("record-run --kind verify|single")
	}
	if tree == "" {
		return fmt.Errorf("record-run needs --tree")
	}
	rc, err := strconv.Atoi(a.flags["rc"])
	if err != nil {
		return fmt.Errorf("record-run needs --rc N")
	}
	return appendJSONL(w.runsPath(), Run{At: w.Stamp(), Kind: kind, Tree: tree, RC: rc, Ticket: a.flags["ticket"]})
}

func workflowCmd(w *Workspace, rest []string, out io.Writer) error {
	sub := "show"
	if len(rest) > 0 {
		sub = rest[0]
	}
	switch sub {
	case "checks":
		names := make([]string, 0, len(checkSpecs))
		for n := range checkSpecs {
			names = append(names, n)
		}
		sort.Strings(names)
		for _, n := range names {
			s := checkSpecs[n]
			arg := ""
			if len(s.Args) > 0 {
				arg = " (" + strings.Join(s.Args, ", ") + ")"
			}
			fmt.Fprintf(out, "%-20s %s%s\n", n, s.Help, arg)
		}
		return nil
	}
	path := ""
	if w != nil {
		path = w.SpecDir + "/workflow.yaml"
	}
	switch sub {
	case "show":
		if data, err := os.ReadFile(path); err == nil {
			_, err = out.Write(data)
			return err
		}
		_, err := out.Write(defaultWorkflow)
		return err
	case "init":
		if w == nil {
			return fmt.Errorf("workspace not initialized (init_repo first)")
		}
		if fileExists(path) {
			return fmt.Errorf("%s already exists", path)
		}
		if err := os.WriteFile(path, defaultWorkflow, 0o644); err != nil {
			return err
		}
		fmt.Fprintf(out, "✓ wrote %s (edit it, then specflow workflow lint)\n", path)
		return nil
	case "lint":
		var wf *Workflow
		var err error
		if data, rerr := os.ReadFile(path); rerr == nil {
			wf, err = parseWorkflow(data, path)
		} else {
			wf, err = parseWorkflow(defaultWorkflow, "built-in workflow")
		}
		if err != nil {
			return err
		}
		if problems := wf.Lint(); len(problems) > 0 {
			fmt.Fprintf(out, "✗ %s\n  %s\n", wf.Source, strings.Join(problems, "\n  "))
			return errRefused{"workflow invalid"}
		}
		fmt.Fprintf(out, "✓ %s: %d states, %d transitions\n", wf.Source, len(wf.States), len(wf.Transitions))
		return nil
	}
	return fmt.Errorf("workflow show|lint|init|checks")
}
