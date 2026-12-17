package main

import (
	"fmt"
	"io"
	"os"
	"os/exec"
	"sort"
	"strings"
)

type Engine struct {
	W   *Workspace
	WF  *Workflow
	T   *Ticket
	Out io.Writer
}

type AdvanceOpts struct {
	DryRun bool
	Reason string // required for a move back
	Note   string // log line
	Quiet  bool   // no prompt after the move
}

// errRefused is returned when the workflow said no; the output already explains why.
type errRefused struct{ msg string }

func (e errRefused) Error() string { return e.msg }

// Evaluate runs a transition's requires that apply to this ticket.
func (en *Engine) Evaluate(tr Transition) []Result {
	ev := &Eval{T: en.T}
	settings := en.T.Settings()
	var out []Result
	for _, c := range tr.Requires {
		if len(c.When) > 0 && !whenMatches(c.When, settings) {
			continue
		}
		out = append(out, ev.Run(c))
	}
	return out
}

func allOK(rs []Result) bool {
	for _, r := range rs {
		if !r.OK {
			return false
		}
	}
	return true
}

// Advance moves the ticket to `to` when the workflow allows it, else explains what is missing.
func (en *Engine) Advance(to string, o AdvanceOpts) error {
	from, status := en.T.State()
	id := en.T.ID()
	if _, ok := en.WF.State(to); !ok {
		return fmt.Errorf("unknown state %q (states: %s)", to, en.stateNames())
	}
	if sync, last := en.T.Sync(); sync == "drift" {
		fmt.Fprintf(en.Out, "✗ %s: spec.md says %s/%s, but the engine last left it at %s/%s.\n",
			id, en.T.FM()["step"], status, last.Step, last.Status)
		fmt.Fprintln(en.Out, "  The state was changed outside the engine (bump or a hand edit). Nothing moved.")
		fmt.Fprintln(en.Out, "  Fix: put it back, or, if the owner agrees with the new state:")
		fmt.Fprintln(en.Out, `       adopt --reason "<why the state changed by hand>"`)
		return errRefused{"state drift"}
	}

	// Re-entering the current state: start or resume work there, no checks.
	if to == from {
		if status == "doing" {
			if !o.Quiet {
				en.PrintPrompt(to, "")
			}
			return nil
		}
		if o.DryRun {
			fmt.Fprintf(en.Out, "%s: %s/%s → %s/doing (resume, no checks)\n", id, from, status, from)
			return nil
		}
		return en.apply(Move{Type: "resume", From: from, To: to, Note: o.Note}, Transition{}, nil, o)
	}

	tr, declared := en.WF.Find(from, to)
	back := !declared && en.WF.IsBack(from, to)
	if !declared && !back {
		fmt.Fprintf(en.Out, "✗ %s: there is no move %s → %s.\n", id, from, to)
		en.printMoves(from)
		return errRefused{"no such transition"}
	}
	if back {
		if en.WF.Back.RequiresReason && strings.TrimSpace(o.Reason) == "" {
			fmt.Fprintf(en.Out, "✗ %s: %s → %s goes back and needs a reason.\n", id, from, to)
			fmt.Fprintf(en.Out, "  Fix: advance %s --reason \"<what sent it back>\"\n", to)
			return errRefused{"back without reason"}
		}
		if o.DryRun {
			fmt.Fprintf(en.Out, "%s: %s → %s (back: %s)\n", id, from, to, o.Reason)
			return nil
		}
		return en.apply(Move{Type: "back", From: from, To: to, Reason: o.Reason, Note: o.Note}, Transition{}, nil, o)
	}

	results := en.Evaluate(tr)
	if o.DryRun || !allOK(results) {
		en.printResults(from, to, results, tr)
		if !allOK(results) {
			if strings.TrimSpace(tr.OnFail) != "" {
				fmt.Fprintf(en.Out, "\n%s\n", strings.TrimSpace(tr.OnFail))
			}
			fmt.Fprintf(en.Out, "\nNothing moved: %s stays at %s.\n", id, from)
			return errRefused{"requirements not met"}
		}
		return nil
	}
	m := Move{Type: "advance", From: from, To: to, Reason: o.Reason, Note: o.Note}
	for _, r := range results {
		m.Checks = append(m.Checks, r.Check.Label())
		if r.Waived != "" {
			m.Waived = append(m.Waived, r.Check.Label()+" ← "+r.Waived)
		}
	}
	return en.apply(m, tr, results, o)
}

func (en *Engine) apply(m Move, tr Transition, results []Result, o AdvanceOpts) error {
	t := en.T
	if sync, _ := t.Sync(); sync == "legacy" {
		fm := t.FM()
		if err := t.RecordMove(Move{Type: "adopt", Step: fm["step"], Status: fm["status"], Reason: "first move through the engine"}); err != nil {
			return err
		}
	}
	m.Step, m.Status = stepStatus(m.To)
	var injected []string
	for _, a := range tr.Will {
		switch a.Action {
		case "tick_criteria":
			ev := &Eval{T: t}
			proven, _ := ev.ProvenCriteria(t.Criteria())
			if err := t.TickCriteria(proven); err != nil {
				return err
			}
		case "append_section":
			path := t.File(a.File)
			data, err := os.ReadFile(path)
			if err != nil {
				return err
			}
			if err := writeAtomic(path, appendToSection(string(data), a.Section, a.Body)); err != nil {
				return err
			}
		case "inject_prompt":
			injected = append(injected, strings.TrimSpace(a.Prompt))
		}
	}
	if err := t.SetFields([][2]string{{"step", m.Step}, {"status", m.Status}, {"updated", en.W.Now().Format("2006-01-02")}}); err != nil {
		return err
	}
	line := moveLine(m)
	if err := t.AppendLog(line); err != nil {
		return err
	}
	_ = t.SetWhereItStands(fmt.Sprintf("%s · %s — %s (%s)", m.Step, m.Status, line, en.W.Stamp()))
	if err := t.RecordMove(m); err != nil {
		return err
	}
	en.syncBoard()

	fmt.Fprintf(en.Out, "✓ %s: %s\n", t.ID(), line)
	for _, r := range results {
		if r.Waived != "" {
			fmt.Fprintf(en.Out, "  waived %s by %s\n", r.Check.Label(), r.Waived)
		}
	}
	if !o.Quiet {
		reason := ""
		if m.Type == "back" {
			reason = m.Reason
		}
		en.PrintPrompt(m.To, reason, injected...)
	}
	return nil
}

func moveLine(m Move) string {
	var s string
	switch m.Type {
	case "resume":
		s = m.To + " resumed"
	case "back":
		s = fmt.Sprintf("%s → %s (back: %s)", m.From, m.To, m.Reason)
	default:
		s = fmt.Sprintf("%s → %s", m.From, m.To)
	}
	if m.Note != "" {
		s += ": " + m.Note
	}
	return s
}

// Block parks the ticket on its current state until the owner unblocks it.
func (en *Engine) Block(reason string) error {
	if strings.TrimSpace(reason) == "" {
		return fmt.Errorf("block needs a reason")
	}
	state, status := en.T.State()
	if status == "blocked" {
		fmt.Fprintf(en.Out, "%s is already blocked at %s\n", en.T.ID(), state)
		return nil
	}
	if sync, _ := en.T.Sync(); sync == "legacy" {
		fm := en.T.FM()
		_ = en.T.RecordMove(Move{Type: "adopt", Step: fm["step"], Status: fm["status"], Reason: "first move through the engine"})
	}
	step := en.T.FM()["step"]
	if err := en.T.SetFields([][2]string{{"status", "blocked"}, {"updated", en.W.Now().Format("2006-01-02")}}); err != nil {
		return err
	}
	line := fmt.Sprintf("%s blocked: %s", state, reason)
	_ = en.T.AppendLog(line)
	_ = en.T.SetWhereItStands(fmt.Sprintf("%s · blocked — %s (%s)", step, reason, en.W.Stamp()))
	if err := en.T.RecordMove(Move{Type: "block", From: state, To: state, Step: step, Status: "blocked", Reason: reason}); err != nil {
		return err
	}
	en.syncBoard()
	fmt.Fprintf(en.Out, "✓ %s: %s\n  Resume with: advance %s\n", en.T.ID(), line, state)
	return nil
}

// Adopt accepts a hand-changed state as the engine's own, with the reason logged.
func (en *Engine) Adopt(reason string) error {
	if strings.TrimSpace(reason) == "" {
		return fmt.Errorf("adopt needs --reason")
	}
	fm := en.T.FM()
	if err := en.T.RecordMove(Move{Type: "adopt", Step: fm["step"], Status: fm["status"], Reason: reason}); err != nil {
		return err
	}
	_ = en.T.AppendLog(fmt.Sprintf("state %s/%s adopted: %s", fm["step"], fm["status"], reason))
	fmt.Fprintf(en.Out, "✓ %s: engine now at %s/%s (%s)\n", en.T.ID(), fm["step"], fm["status"], reason)
	return nil
}

func (en *Engine) syncBoard() {
	if en.W.FlowScript == "" || os.Getenv("SPEC_FLOW_NO_BOARD") == "1" {
		return
	}
	cmd := exec.Command("bash", "-c", `. "$0" >/dev/null 2>&1 && board_sync >/dev/null 2>&1`, en.W.FlowScript)
	cmd.Dir = en.W.Repo
	cmd.Env = append(os.Environ(), "SPEC_NO_OPEN=1")
	_ = cmd.Run()
}

// --- output ---------------------------------------------------------------------------------

func (en *Engine) stateNames() string {
	var n []string
	for _, s := range en.WF.States {
		n = append(n, s.Name)
	}
	return strings.Join(n, ", ")
}

func (en *Engine) printResults(from, to string, rs []Result, tr Transition) {
	verdict := "ready"
	if !allOK(rs) {
		verdict = "refused"
	}
	fmt.Fprintf(en.Out, "%s %s: %s → %s %s\n", mark(allOK(rs)), en.T.ID(), from, to, verdict)
	if len(rs) == 0 {
		fmt.Fprintln(en.Out, "  (no requirements)")
	}
	for _, r := range rs {
		line := fmt.Sprintf("  %s %s", mark(r.OK), r.Check.Label())
		if r.Detail != "" {
			line += ": " + r.Detail
		}
		if r.Waived != "" {
			line += " — waived by " + r.Waived
		}
		fmt.Fprintln(en.Out, line)
		if !r.OK {
			for _, f := range r.Fix {
				fmt.Fprintf(en.Out, "      Fix: %s\n", f)
			}
		}
	}
	if len(tr.Will) > 0 && allOK(rs) {
		var w []string
		for _, a := range tr.Will {
			w = append(w, a.Action)
		}
		fmt.Fprintf(en.Out, "  Will: %s\n", strings.Join(w, ", "))
	}
}

func mark(ok bool) string {
	if ok {
		return "✓"
	}
	return "✗"
}

func (en *Engine) printMoves(from string) {
	var fwd []string
	for _, tr := range en.WF.From(from) {
		fwd = append(fwd, tr.To)
	}
	var back []string
	for _, s := range en.WF.States {
		if en.WF.IsBack(from, s.Name) {
			back = append(back, s.Name)
		}
	}
	if len(fwd) > 0 {
		fmt.Fprintf(en.Out, "  From %s: advance %s\n", from, strings.Join(fwd, " | "))
	}
	if len(back) > 0 {
		fmt.Fprintf(en.Out, "  Back (with --reason): %s\n", strings.Join(back, " | "))
	}
}

// Status prints where the ticket is and what every forward move still needs.
func (en *Engine) Status() {
	t := en.T
	fm := t.FM()
	state, status := t.State()
	s := t.Settings()
	fmt.Fprintf(en.Out, "%s — %s\n", fm["id"], fm["title"])
	fmt.Fprintf(en.Out, "state: %s (%s) · level %s · rigor %s · buildMode %s · mode %s\n",
		state, status, s["level"], s["rigor"], s["buildMode"], s["mode"])
	switch sync, last := t.Sync(); sync {
	case "legacy":
		fmt.Fprintln(en.Out, "engine: no moves recorded yet (the first advance adopts the current state)")
	case "drift":
		fmt.Fprintf(en.Out, "engine: DRIFT — last recorded %s/%s; spec.md was changed outside the engine (adopt --reason …)\n", last.Step, last.Status)
	default:
		fmt.Fprintf(en.Out, "engine: in sync (last move %s, %s)\n", moveLine(last), last.At)
	}
	if approvals := t.Approvals(); len(approvals) > 0 {
		keys := make([]string, 0, len(approvals))
		for k := range approvals {
			keys = append(keys, k)
		}
		sort.Strings(keys)
		fmt.Fprintln(en.Out, "owner approvals:")
		for _, k := range keys {
			fmt.Fprintf(en.Out, "  %s — %q (%s)\n", k, approvals[k].Words, approvals[k].At)
		}
	}
	fmt.Fprintln(en.Out)
	trs := en.WF.From(state)
	if len(trs) == 0 {
		fmt.Fprintln(en.Out, "no moves forward from here")
	}
	for _, tr := range trs {
		en.printResults(state, tr.To, en.Evaluate(tr), tr)
	}
	var back []string
	for _, st := range en.WF.States {
		if en.WF.IsBack(state, st.Name) {
			back = append(back, st.Name)
		}
	}
	if len(back) > 0 {
		fmt.Fprintf(en.Out, "back (needs --reason): %s\n", strings.Join(back, " | "))
	}
}

// PrintPrompt is the just-in-time brief for the state the ticket is in: what to do now, the
// anchor it must not drift from, its rules, what can start, and what the next move needs.
func (en *Engine) PrintPrompt(state, backReason string, injected ...string) {
	t := en.T
	st, _ := en.WF.State(state)
	text := t.Text()
	fmt.Fprintln(en.Out)
	head := "Now: " + state
	if st.Command != "" {
		head += " — " + st.Command
	}
	fmt.Fprintln(en.Out, head)
	if backReason != "" {
		fmt.Fprintf(en.Out, "  Sent back: %s\n", backReason)
	}
	if p := strings.TrimSpace(st.Prompt); p != "" {
		fmt.Fprintln(en.Out, indent(p, "  "))
	}
	for _, p := range injected {
		fmt.Fprintln(en.Out, indent(p, "  "))
	}
	if anchor, ok := section(text, "Goal Anchor"); ok && strings.TrimSpace(anchor) != "" {
		fmt.Fprintln(en.Out, "\nGoal Anchor")
		fmt.Fprintln(en.Out, indent(strings.Trim(anchor, "\n"), "  "))
	}
	if rules, ok := section(text, "Rules"); ok && strings.TrimSpace(rules) != "" {
		fmt.Fprintln(en.Out, "\nRules pinned for this ticket")
		fmt.Fprintln(en.Out, indent(strings.Trim(rules, "\n"), "  "))
	}
	if state == "developer" || state == "architect" {
		tasks := t.Tasks()
		open := t.W.OpenQuestions(t.ID())
		if ready := t.Ready(tasks, open); len(ready) > 0 {
			fmt.Fprintln(en.Out, "\nReady tasks")
			for _, r := range ready {
				fmt.Fprintf(en.Out, "  %s (%s) %s\n", r.ID, r.Size, r.Title)
			}
		}
		if len(open) > 0 {
			fmt.Fprintln(en.Out, "\nOpen questions")
			keys := make([]string, 0, len(open))
			for k := range open {
				keys = append(keys, k)
			}
			sort.Strings(keys)
			for _, k := range keys {
				fmt.Fprintf(en.Out, "  %s %s\n", k, open[k].Question)
			}
		}
	}
	trs := en.WF.From(state)
	if len(trs) > 0 {
		fmt.Fprintln(en.Out, "\nNext move")
		settings := t.Settings()
		for _, tr := range trs {
			var reqs []string
			for _, c := range tr.Requires {
				if len(c.When) == 0 || whenMatches(c.When, settings) {
					reqs = append(reqs, c.Label())
				}
			}
			r := "no requirements"
			if len(reqs) > 0 {
				r = "requires " + strings.Join(reqs, ", ")
			}
			fmt.Fprintf(en.Out, "  advance %s — %s\n", tr.To, r)
		}
		fmt.Fprintln(en.Out, "  (advance <state> --dry-run shows what is still missing)")
	}
}
