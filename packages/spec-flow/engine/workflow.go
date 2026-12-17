package main

import (
	"bytes"
	_ "embed"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"

	"gopkg.in/yaml.v3"
)

//go:embed workflow.default.yaml
var defaultWorkflow []byte

// Workflow is the contract: the states a ticket can be in and the guarded moves between them.
type Workflow struct {
	Version     int          `yaml:"version"`
	States      []State      `yaml:"states"`
	Back        Back         `yaml:"back"`
	Transitions []Transition `yaml:"transitions"`

	Source string `yaml:"-"`
}

type State struct {
	Name    string `yaml:"name"`
	Command string `yaml:"command"`
	Prompt  string `yaml:"prompt"`
}

type Back struct {
	RequiresReason bool `yaml:"requires_reason"`
}

type Transition struct {
	From     string   `yaml:"from"`
	To       string   `yaml:"to"`
	Requires []Check  `yaml:"requires"`
	Will     []Action `yaml:"will"`
	OnFail   string   `yaml:"on_fail"`
}

type Check struct {
	Check      string         `yaml:"check"`
	File       string         `yaml:"file"`
	Section    string         `yaml:"section"`
	Gate       string         `yaml:"gate"`
	Run        string         `yaml:"run"`
	When       map[string]any `yaml:"when"`
	OrApproval string         `yaml:"or_approval"`
}

type Action struct {
	Action  string `yaml:"action"`
	Prompt  string `yaml:"prompt"`
	File    string `yaml:"file"`
	Section string `yaml:"section"`
	Body    string `yaml:"body"`
}

// Label is how a check is named in output: the check, plus its argument when it has one.
func (c Check) Label() string {
	switch c.Check {
	case "section_filled":
		return fmt.Sprintf("section_filled %s › %s", c.File, c.Section)
	case "approval":
		return "approval " + c.Gate
	case "flow", "command":
		return c.Check + " " + c.Run
	}
	return c.Check
}

var whenKeys = map[string]bool{"level": true, "rigor": true, "buildMode": true, "mode": true}

var actionNames = map[string]bool{"tick_criteria": true, "inject_prompt": true, "append_section": true}

func parseWorkflow(data []byte, source string) (*Workflow, error) {
	dec := yaml.NewDecoder(bytes.NewReader(data))
	dec.KnownFields(true)
	var wf Workflow
	if err := dec.Decode(&wf); err != nil {
		return nil, fmt.Errorf("%s: %w", source, err)
	}
	wf.Source = source
	return &wf, nil
}

// loadWorkflow reads .spec-flow/workflow.yaml when the repo has one, else the built-in contract.
func loadWorkflow(specDir string) (*Workflow, error) {
	path := filepath.Join(specDir, "workflow.yaml")
	data, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		return parseWorkflow(defaultWorkflow, "built-in workflow")
	}
	if err != nil {
		return nil, err
	}
	wf, err := parseWorkflow(data, path)
	if err != nil {
		return nil, err
	}
	if problems := wf.Lint(); len(problems) > 0 {
		return nil, fmt.Errorf("%s is invalid (specflow workflow lint):\n  %s", path, strings.Join(problems, "\n  "))
	}
	return wf, nil
}

func (wf *Workflow) State(name string) (State, bool) {
	for _, s := range wf.States {
		if s.Name == name {
			return s, true
		}
	}
	return State{}, false
}

func (wf *Workflow) order(name string) int {
	for i, s := range wf.States {
		if s.Name == name {
			return i
		}
	}
	return -1
}

func (wf *Workflow) Find(from, to string) (Transition, bool) {
	for _, t := range wf.Transitions {
		if t.From == from && t.To == to {
			return t, true
		}
	}
	return Transition{}, false
}

func (wf *Workflow) From(from string) []Transition {
	var out []Transition
	for _, t := range wf.Transitions {
		if t.From == from {
			out = append(out, t)
		}
	}
	return out
}

// IsBack reports a move to an earlier state: allowed without a declared transition, with a reason.
func (wf *Workflow) IsBack(from, to string) bool {
	f, t := wf.order(from), wf.order(to)
	return f >= 0 && t >= 0 && t < f && to != "new"
}

// Lint returns every problem in the workflow; empty means it loads and every reference resolves.
func (wf *Workflow) Lint() []string {
	var out []string
	if wf.Version != 1 {
		out = append(out, fmt.Sprintf("version: %d is not supported (use 1)", wf.Version))
	}
	seen := map[string]bool{}
	for i, s := range wf.States {
		switch {
		case s.Name == "":
			out = append(out, fmt.Sprintf("states[%d]: name is empty", i))
		case seen[s.Name]:
			out = append(out, fmt.Sprintf("states[%d]: %q is declared twice", i, s.Name))
		}
		seen[s.Name] = true
	}
	for _, want := range []string{"new", "closed"} {
		if !seen[want] {
			out = append(out, fmt.Sprintf("states: %q is required", want))
		}
	}
	pairs := map[string]bool{}
	reached := map[string]bool{"new": true}
	for i, t := range wf.Transitions {
		where := fmt.Sprintf("transitions[%d] %s → %s", i, t.From, t.To)
		if !seen[t.From] {
			out = append(out, where+": unknown from state")
		}
		if !seen[t.To] {
			out = append(out, where+": unknown to state")
		}
		if t.From == t.To {
			out = append(out, where+": from and to are the same state")
		}
		key := t.From + "→" + t.To
		if pairs[key] {
			out = append(out, where+": declared twice")
		}
		pairs[key] = true
		reached[t.To] = true
		for j, c := range t.Requires {
			for _, p := range lintCheck(c) {
				out = append(out, fmt.Sprintf("%s requires[%d]: %s", where, j, p))
			}
		}
		for j, a := range t.Will {
			if !actionNames[a.Action] {
				out = append(out, fmt.Sprintf("%s will[%d]: unknown action %q", where, j, a.Action))
			}
			if a.Action == "append_section" && (a.File == "" || a.Section == "" || a.Body == "") {
				out = append(out, fmt.Sprintf("%s will[%d]: append_section needs file, section and body", where, j))
			}
			if a.Action == "inject_prompt" && strings.TrimSpace(a.Prompt) == "" {
				out = append(out, fmt.Sprintf("%s will[%d]: inject_prompt needs prompt", where, j))
			}
		}
	}
	for _, s := range wf.States {
		if s.Name != "" && !reached[s.Name] {
			out = append(out, fmt.Sprintf("state %q: no transition leads to it", s.Name))
		}
	}
	return out
}

func lintCheck(c Check) []string {
	var out []string
	spec, ok := checkSpecs[c.Check]
	if !ok {
		names := make([]string, 0, len(checkSpecs))
		for n := range checkSpecs {
			names = append(names, n)
		}
		sort.Strings(names)
		return []string{fmt.Sprintf("unknown check %q (known: %s)", c.Check, strings.Join(names, ", "))}
	}
	args := map[string]string{"file": c.File, "section": c.Section, "gate": c.Gate, "run": c.Run}
	for _, a := range spec.Args {
		if strings.TrimSpace(args[a]) == "" {
			out = append(out, fmt.Sprintf("%s needs %s", c.Check, a))
		}
	}
	if c.Check == "section_filled" && c.File != "" {
		if _, err := fileKind(c.File); err != nil {
			out = append(out, err.Error())
		}
	}
	for k := range c.When {
		if !whenKeys[k] {
			out = append(out, fmt.Sprintf("when: unknown key %q (level, rigor, buildMode, mode)", k))
		}
	}
	return out
}

func fileKind(file string) (string, error) {
	switch {
	case file == "spec", file == "summary":
		return file, nil
	case strings.HasPrefix(file, "note:"):
		if _, ok := noteFiles[strings.TrimPrefix(file, "note:")]; ok {
			return file, nil
		}
	}
	return "", fmt.Errorf("file %q: use spec, summary or note:<analyst|researcher|architect|developer|qa>", file)
}

// whenMatches is true when every key of `when` matches the ticket's setting.
func whenMatches(when map[string]any, settings map[string]string) bool {
	for k, v := range when {
		have := settings[k]
		switch vv := v.(type) {
		case string:
			if have != vv {
				return false
			}
		case []any:
			hit := false
			for _, x := range vv {
				if fmt.Sprint(x) == have {
					hit = true
				}
			}
			if !hit {
				return false
			}
		default:
			if fmt.Sprint(vv) != have {
				return false
			}
		}
	}
	return true
}
