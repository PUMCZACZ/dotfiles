package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

// Every record the engine writes is append-only JSONL next to the ticket (or in telemetry/),
// so what happened can be replayed and nothing the agent writes by hand replaces it.

func appendJSONL(path string, v any) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	data, err := json.Marshal(v)
	if err != nil {
		return err
	}
	f, err := os.OpenFile(path, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	defer f.Close()
	_, err = f.Write(append(data, '\n'))
	return err
}

func readJSONL[T any](path string) ([]T, error) {
	f, err := os.Open(path)
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var out []T
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 1024*1024), 16*1024*1024)
	for sc.Scan() {
		line := strings.TrimSpace(sc.Text())
		if line == "" {
			continue
		}
		var v T
		if json.Unmarshal([]byte(line), &v) == nil {
			out = append(out, v)
		}
	}
	return out, sc.Err()
}

// --- moves -----------------------------------------------------------------------

type Move struct {
	At     string   `json:"at"`
	Type   string   `json:"type"` // advance | back | block | resume | adopt
	From   string   `json:"from,omitempty"`
	To     string   `json:"to,omitempty"`
	Step   string   `json:"step"`
	Status string   `json:"status"`
	Reason string   `json:"reason,omitempty"`
	Note   string   `json:"note,omitempty"`
	Checks []string `json:"checks,omitempty"`
	Waived []string `json:"waived,omitempty"`
}

func (t *Ticket) movesPath() string { return filepath.Join(t.Dir, "transitions.jsonl") }

func (t *Ticket) Moves() []Move {
	m, _ := readJSONL[Move](t.movesPath())
	return m
}

func (t *Ticket) RecordMove(m Move) error {
	m.At = t.W.Stamp()
	return appendJSONL(t.movesPath(), m)
}

// Sync says whether spec.md's step/status is the one the engine last wrote. "legacy" is a
// ticket the engine never moved; "drift" means someone changed it by hand or with bump.
func (t *Ticket) Sync() (string, Move) {
	moves := t.Moves()
	if len(moves) == 0 {
		return "legacy", Move{}
	}
	last := moves[len(moves)-1]
	fm := t.FM()
	if fm["step"] == last.Step && fm["status"] == last.Status {
		return "ok", last
	}
	return "drift", last
}

// --- owner approvals -------------------------------------------------------------

type Approval struct {
	At    string `json:"at"`
	Gate  string `json:"gate"`
	Words string `json:"words"`
	Tree  string `json:"tree,omitempty"`
}

func (t *Ticket) approvalsPath() string { return filepath.Join(t.Dir, "approvals.jsonl") }

func (t *Ticket) Approvals() map[string]Approval {
	list, _ := readJSONL[Approval](t.approvalsPath())
	out := map[string]Approval{}
	for _, a := range list {
		if a.Words == "" {
			delete(out, a.Gate) // a revoke
			continue
		}
		out[a.Gate] = a
	}
	return out
}

// --- proofs: acceptance criterion → test ------------------------------------------

type Proof struct {
	At   string `json:"at"`
	AC   string `json:"ac"`
	Test string `json:"test,omitempty"`
}

func (t *Ticket) proofsPath() string { return filepath.Join(t.Dir, "proofs.jsonl") }

// Proofs folds the log: a record without a test clears the criterion's links.
func (t *Ticket) Proofs() map[string][]string {
	list, _ := readJSONL[Proof](t.proofsPath())
	out := map[string][]string{}
	for _, p := range list {
		if p.Test == "" {
			delete(out, p.AC)
			continue
		}
		dup := false
		for _, x := range out[p.AC] {
			dup = dup || x == p.Test
		}
		if !dup {
			out[p.AC] = append(out[p.AC], p.Test)
		}
	}
	return out
}

// --- test runs and per-test state (written by run_tests / test_catches.py) ---------

type Run struct {
	At     string `json:"at"`
	Kind   string `json:"kind"`
	Tree   string `json:"tree"`
	RC     int    `json:"rc"`
	Ticket string `json:"ticket,omitempty"`
}

func (w *Workspace) runsPath() string { return filepath.Join(w.TelemetryDir(), "runs.jsonl") }

func (w *Workspace) LastRun(kind string) (Run, bool) {
	runs, _ := readJSONL[Run](w.runsPath())
	for i := len(runs) - 1; i >= 0; i-- {
		if runs[i].Kind == kind {
			return runs[i], true
		}
	}
	return Run{}, false
}

type TestState struct {
	Status string `json:"status"`
	Tree   string `json:"tree"`
}

func (w *Workspace) TestStates() map[string]TestState {
	out := map[string]TestState{}
	data, err := os.ReadFile(filepath.Join(w.TelemetryDir(), "test-state.json"))
	if err == nil {
		_ = json.Unmarshal(data, &out)
	}
	return out
}

// --- decision ledger (decisions.py fold, just what the gates need) -----------------

type Decision struct {
	ID       string   `json:"id"`
	Type     string   `json:"type"`
	Question string   `json:"question"`
	Options  []string `json:"options"`
	Ticket   string   `json:"ticket"`
	status   string
}

// OpenQuestions returns the ledger's open questions raised by ticket id ("" = all).
func (w *Workspace) OpenQuestions(id string) map[string]Decision {
	events, _ := readJSONL[Decision](w.DecisionsPath())
	ledger := map[string]*Decision{}
	for _, e := range events {
		e := e
		switch e.Type {
		case "open":
			e.status = "open"
			ledger[e.ID] = &e
		case "decision":
			e.status = "decided"
			ledger[e.ID] = &e
		case "answer":
			if d := ledger[e.ID]; d != nil {
				d.status = "decided"
			}
		case "supersede":
			if d := ledger[e.ID]; d != nil {
				d.status = "superseded"
			}
		}
	}
	out := map[string]Decision{}
	for k, d := range ledger {
		if d.status == "open" && (id == "" || d.Ticket == id) {
			out[k] = *d
		}
	}
	return out
}

// --- the tree a run or a gate saw ----------------------------------------------------

// snapTree is flow.sh's snap: tracked + untracked files (minus ignored, so minus .spec-flow/)
// written as a tree object through a private index copy; the real index is never touched.
func snapTree(repo string) (string, error) {
	gitPath, err := exec.Command("git", "-C", repo, "rev-parse", "--path-format=absolute", "--git-path", "index").Output()
	if err != nil {
		return "", fmt.Errorf("snap: %s is not a git repo", repo)
	}
	tmp, err := os.CreateTemp("", "specflow-index-*")
	if err != nil {
		return "", err
	}
	tmp.Close()
	defer os.Remove(tmp.Name())
	if data, err := os.ReadFile(strings.TrimSpace(string(gitPath))); err == nil {
		_ = os.WriteFile(tmp.Name(), data, 0o600)
	} else {
		os.Remove(tmp.Name())
	}
	env := append(os.Environ(), "GIT_INDEX_FILE="+tmp.Name())
	add := exec.Command("git", "-C", repo, "add", "-A")
	add.Env = env
	if out, err := add.CombinedOutput(); err != nil {
		return "", fmt.Errorf("snap: git add -A failed: %s", strings.TrimSpace(string(out)))
	}
	wt := exec.Command("git", "-C", repo, "write-tree")
	wt.Env = env
	out, err := wt.Output()
	if err != nil {
		return "", fmt.Errorf("snap: git write-tree failed")
	}
	return strings.TrimSpace(string(out)), nil
}

func short(sha string) string {
	if len(sha) > 10 {
		return sha[:10]
	}
	return sha
}
