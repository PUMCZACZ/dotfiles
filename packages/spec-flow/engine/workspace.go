package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

const placeholder = "(do doprecyzowania)"

var noteFiles = map[string]string{
	"analyst":    "01-analyst.md",
	"researcher": "02-researcher.md",
	"architect":  "03-architect.md",
	"developer":  "04-developer.md",
	"qa":         "05-qa.md",
}

// Workspace is one repo's .spec-flow/ plus where flow.sh lives.
type Workspace struct {
	Repo       string
	SpecDir    string
	Config     map[string]any
	FlowScript string
	Now        func() time.Time
}

func openWorkspace(repo string) (*Workspace, error) {
	if repo == "" {
		out, err := exec.Command("git", "rev-parse", "--show-toplevel").Output()
		if err == nil {
			repo = strings.TrimSpace(string(out))
		} else if repo, err = os.Getwd(); err != nil {
			return nil, err
		}
	}
	abs, err := filepath.Abs(repo)
	if err != nil {
		return nil, err
	}
	specDir := os.Getenv("SPEC_FLOW_DIR")
	if specDir == "" {
		specDir = filepath.Join(abs, ".spec-flow")
	}
	w := &Workspace{Repo: abs, SpecDir: specDir, Config: map[string]any{}, Now: time.Now}
	if data, err := os.ReadFile(filepath.Join(specDir, "config.json")); err == nil {
		if err := json.Unmarshal(data, &w.Config); err != nil {
			return nil, fmt.Errorf("%s: %w", filepath.Join(specDir, "config.json"), err)
		}
	} else if errors.Is(err, os.ErrNotExist) {
		return nil, fmt.Errorf("workspace not initialized: %s/config.json missing (init_repo or /spec-board init)", specDir)
	}
	w.FlowScript = findFlowScript()
	return w, nil
}

// findFlowScript: $SPEC_FLOW_SCRIPT, then the skill this binary ships in, then the installed skill.
func findFlowScript() string {
	cands := []string{os.Getenv("SPEC_FLOW_SCRIPT")}
	if exe, err := os.Executable(); err == nil {
		if real, err := filepath.EvalSymlinks(exe); err == nil {
			exe = real
		}
		cands = append(cands, filepath.Join(filepath.Dir(exe), "..", "scripts", "flow.sh"))
	}
	if home, err := os.UserHomeDir(); err == nil {
		cands = append(cands,
			filepath.Join(home, ".agents", "skills", "spec-flow", "scripts", "flow.sh"),
			filepath.Join(home, ".claude", "skills", "spec-flow", "scripts", "flow.sh"))
	}
	for _, c := range cands {
		if c == "" {
			continue
		}
		if st, err := os.Stat(c); err == nil && !st.IsDir() {
			abs, _ := filepath.Abs(c)
			return abs
		}
	}
	return ""
}

// Cfg reads a dot path from config.json; nil when absent.
func (w *Workspace) Cfg(path string) any {
	var cur any = w.Config
	for _, part := range strings.Split(path, ".") {
		m, ok := cur.(map[string]any)
		if !ok {
			return nil
		}
		if cur, ok = m[part]; !ok {
			return nil
		}
	}
	return cur
}

func (w *Workspace) CfgString(path, def string) string {
	switch v := w.Cfg(path).(type) {
	case nil:
		return def
	case string:
		if v == "" {
			return def
		}
		return v
	default:
		return fmt.Sprint(v)
	}
}

func (w *Workspace) path(cfgKey, def string) string {
	p := w.CfgString(cfgKey, "")
	if p == "" {
		return def
	}
	if !filepath.IsAbs(p) {
		p = filepath.Join(w.Repo, p)
	}
	return p
}

func (w *Workspace) TelemetryDir() string {
	return w.path("paths.telemetry", filepath.Join(w.SpecDir, "telemetry"))
}

func (w *Workspace) DecisionsPath() string {
	return w.path("paths.decisions", filepath.Join(w.SpecDir, "decisions.jsonl"))
}

func (w *Workspace) Stamp() string { return w.Now().Format("2006-01-02 15:04") }

// --- tickets -----------------------------------------------------------------

type Ticket struct {
	W    *Workspace
	Spec string
	Dir  string
}

func (w *Workspace) ResolveTicket(id, specPath string) (*Ticket, error) {
	if specPath != "" {
		if _, err := os.Stat(specPath); err != nil {
			return nil, fmt.Errorf("spec %s: %w", specPath, err)
		}
		abs, _ := filepath.Abs(specPath)
		return &Ticket{W: w, Spec: abs, Dir: filepath.Dir(abs)}, nil
	}
	tickets := filepath.Join(w.SpecDir, "tickets")
	if id != "" {
		matches, _ := filepath.Glob(filepath.Join(tickets, id+"-*", "spec.md"))
		if len(matches) == 0 {
			return nil, fmt.Errorf("no ticket %s in %s", id, tickets)
		}
		return &Ticket{W: w, Spec: matches[0], Dir: filepath.Dir(matches[0])}, nil
	}
	branch := ""
	if out, err := exec.Command("git", "-C", w.Repo, "branch", "--show-current").Output(); err == nil {
		branch = strings.TrimSpace(string(out))
	}
	all, _ := filepath.Glob(filepath.Join(tickets, "*", "spec.md"))
	sort.Strings(all)
	var open []string
	for _, s := range all {
		fm := readFrontmatter(s)
		if fm["branch"] == branch && fm["status"] != "done" {
			open = append(open, s)
		}
	}
	switch len(open) {
	case 1:
		return &Ticket{W: w, Spec: open[0], Dir: filepath.Dir(open[0])}, nil
	case 0:
		return nil, fmt.Errorf("no open ticket on branch %q: pass --id", branch)
	}
	return nil, fmt.Errorf("several open tickets on branch %q: pass --id (%s)", branch, strings.Join(open, ", "))
}

func (t *Ticket) Text() string {
	data, _ := os.ReadFile(t.Spec)
	return string(data)
}

func (t *Ticket) FM() map[string]string { return readFrontmatter(t.Spec) }

func (t *Ticket) ID() string { return t.FM()["id"] }

// Settings are the values `when:` matches, with the repo defaults resolve_spec uses.
func (t *Ticket) Settings() map[string]string {
	fm := t.FM()
	get := func(key, cfgKey, def string) string {
		if v := fm[key]; v != "" {
			return v
		}
		return t.W.CfgString(cfgKey, def)
	}
	return map[string]string{
		"level":     get("level", "defaults.level", "medium"),
		"rigor":     get("rigor", "defaults.rigor", "pragmatic"),
		"buildMode": get("buildMode", "defaults.buildMode", "step-by-step"),
		"mode":      get("mode", "defaults.executionMode", "session"),
	}
}

// State maps spec.md's step/status onto one workflow state.
func (t *Ticket) State() (state, status string) {
	return stateOf(t.FM()["step"], t.FM()["status"])
}

func stateOf(step, status string) (string, string) {
	switch {
	case status == "todo":
		return "new", status
	case step == "done" && status == "done":
		return "closed", status
	}
	return step, status
}

// stepStatus is the inverse: what spec.md says when a ticket enters a state.
func stepStatus(state string) (string, string) {
	switch state {
	case "closed":
		return "done", "done"
	case "new":
		return "analyst", "todo"
	}
	return state, "doing"
}

func (t *Ticket) File(kind string) string {
	switch {
	case kind == "spec":
		return t.Spec
	case kind == "summary":
		return filepath.Join(t.Dir, "summary.md")
	case strings.HasPrefix(kind, "note:"):
		return filepath.Join(t.Dir, "notes", noteFiles[strings.TrimPrefix(kind, "note:")])
	}
	return ""
}

func (t *Ticket) SetFields(fields [][2]string) error {
	text := t.Text()
	for _, f := range fields {
		text = updateFrontmatter(text, f[0], f[1])
	}
	return writeAtomic(t.Spec, text)
}

func (t *Ticket) AppendLog(msg string) error {
	f, err := os.OpenFile(t.Spec, os.O_APPEND|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	defer f.Close()
	_, err = fmt.Fprintf(f, "- %s — %s\n", t.W.Stamp(), msg)
	return err
}

// SetWhereItStands mirrors bump: the summary's "Where it stands" holds the latest move only.
func (t *Ticket) SetWhereItStands(line string) error {
	path := t.File("summary")
	data, err := os.ReadFile(path)
	if err != nil {
		return nil
	}
	text, ok := replaceSection(string(data), "Where it stands", line)
	if !ok {
		return nil
	}
	return writeAtomic(path, text)
}

// --- markdown helpers ------------------------------------------------------------

func readFrontmatter(path string) map[string]string {
	data, err := os.ReadFile(path)
	if err != nil {
		return map[string]string{}
	}
	fm, _ := splitFrontmatter(string(data))
	return fm
}

func splitFrontmatter(text string) (map[string]string, string) {
	fm := map[string]string{}
	lines := strings.Split(text, "\n")
	if len(lines) == 0 || strings.TrimSpace(lines[0]) != "---" {
		return fm, text
	}
	for i := 1; i < len(lines); i++ {
		if strings.TrimSpace(lines[i]) == "---" {
			return fm, strings.Join(lines[i+1:], "\n")
		}
		if k, v, ok := strings.Cut(lines[i], ":"); ok {
			fm[strings.TrimSpace(k)] = strings.TrimSpace(v)
		}
	}
	return fm, text
}

// updateFrontmatter sets key in the first frontmatter block; a new key goes before `branch:`
// (or the closing ---), the same place flow.sh's _update_fm_field puts it.
func updateFrontmatter(text, key, val string) string {
	lines := strings.Split(text, "\n")
	if len(lines) == 0 || strings.TrimSpace(lines[0]) != "---" {
		return text
	}
	end, anchor := -1, -1
	for i := 1; i < len(lines); i++ {
		if strings.TrimSpace(lines[i]) == "---" {
			end = i
			break
		}
		if strings.HasPrefix(lines[i], key+":") {
			lines[i] = key + ": " + val
			return strings.Join(lines, "\n")
		}
		if strings.HasPrefix(lines[i], "branch:") && anchor < 0 {
			anchor = i
		}
	}
	if end < 0 {
		return text
	}
	at := end
	if anchor >= 0 {
		at = anchor
	}
	lines = append(lines[:at], append([]string{key + ": " + val}, lines[at:]...)...)
	return strings.Join(lines, "\n")
}

// section returns the body under "## name" up to the next "## " heading; ok is false without it.
func section(text, name string) (string, bool) {
	lines := strings.Split(text, "\n")
	for i, l := range lines {
		if strings.TrimRight(l, " \t") != "## "+name {
			continue
		}
		var body []string
		for _, b := range lines[i+1:] {
			if strings.HasPrefix(b, "## ") {
				break
			}
			body = append(body, b)
		}
		return strings.Join(body, "\n"), true
	}
	return "", false
}

func replaceSection(text, name, body string) (string, bool) {
	lines := strings.Split(text, "\n")
	for i, l := range lines {
		if strings.TrimRight(l, " \t") != "## "+name {
			continue
		}
		j := i + 1
		for j < len(lines) && !strings.HasPrefix(lines[j], "## ") {
			j++
		}
		repl := []string{l, "", strings.TrimRight(body, "\n"), ""}
		out := append(append(append([]string{}, lines[:i]...), repl...), lines[j:]...)
		return strings.Join(out, "\n"), true
	}
	return text, false
}

// appendToSection adds body at the end of "## name", creating the section at the end of the file.
func appendToSection(text, name, body string) string {
	body = strings.TrimRight(body, "\n")
	cur, ok := section(text, name)
	if !ok {
		return strings.TrimRight(text, "\n") + "\n\n## " + name + "\n\n" + body + "\n"
	}
	if strings.Contains(cur, body) {
		return text
	}
	newBody := strings.TrimRight(cur, "\n \t")
	if strings.TrimSpace(newBody) == "" {
		newBody = body
	} else {
		newBody = strings.Trim(newBody, "\n") + "\n" + body
	}
	out, _ := replaceSection(text, name, newBody)
	return out
}

// --- acceptance criteria -----------------------------------------------------

var acLine = regexp.MustCompile(`^(\s*[-*]\s+\[)([ xX])(\]\s+)(AC[0-9]+)\b\s*(?:[—–:-]\s*)?(.*)$`)

type Criterion struct {
	ID      string
	Text    string
	Checked bool
}

func (t *Ticket) Criteria() []Criterion {
	anchor, _ := section(t.Text(), "Goal Anchor")
	var out []Criterion
	for _, l := range strings.Split(anchor, "\n") {
		if m := acLine.FindStringSubmatch(l); m != nil {
			out = append(out, Criterion{ID: m[4], Text: strings.TrimSpace(m[5]), Checked: m[2] != " "})
		}
	}
	return out
}

// TickCriteria ticks the AC boxes whose id is in proven, only inside ## Goal Anchor.
func (t *Ticket) TickCriteria(proven map[string]bool) error {
	lines := strings.Split(t.Text(), "\n")
	in := false
	for i, l := range lines {
		if strings.HasPrefix(l, "## ") {
			in = strings.TrimRight(l, " \t") == "## Goal Anchor"
			continue
		}
		if !in {
			continue
		}
		if m := acLine.FindStringSubmatch(l); m != nil && proven[m[4]] {
			lines[i] = strings.Replace(l, "[ ]", "[x]", 1)
		}
	}
	return writeAtomic(t.Spec, strings.Join(lines, "\n"))
}

// --- tasks ---------------------------------------------------------------------

type Task struct {
	ID, Title, Status, Size string
	Needs, Waits            []string
}

func parseList(raw string) []string {
	raw = strings.TrimSpace(raw)
	raw = strings.TrimSuffix(strings.TrimPrefix(raw, "["), "]")
	var out []string
	for _, x := range strings.Split(raw, ",") {
		if x = strings.TrimSpace(x); x != "" {
			out = append(out, x)
		}
	}
	return out
}

func (t *Ticket) Tasks() []Task {
	paths, _ := filepath.Glob(filepath.Join(t.Dir, "tasks", "T*.md"))
	var out []Task
	for _, p := range paths {
		fm := readFrontmatter(p)
		status := fm["status"]
		if status == "" {
			status = "todo"
		}
		out = append(out, Task{ID: fm["id"], Title: fm["title"], Status: status, Size: fm["size"],
			Needs: parseList(fm["needs"]), Waits: parseList(fm["waits"])})
	}
	sort.Slice(out, func(i, j int) bool { return taskNum(out[i].ID) < taskNum(out[j].ID) })
	return out
}

func taskNum(id string) int {
	n := 0
	fmt.Sscanf(strings.TrimPrefix(id, "T"), "%d", &n)
	return n
}

// Ready mirrors task_ready: todo, every need done, every wait answered.
func (t *Ticket) Ready(tasks []Task, open map[string]Decision) []Task {
	done := map[string]bool{}
	for _, x := range tasks {
		if x.Status == "done" {
			done[x.ID] = true
		}
	}
	var out []Task
	for _, x := range tasks {
		if x.Status != "todo" {
			continue
		}
		ok := true
		for _, n := range x.Needs {
			ok = ok && done[n]
		}
		for _, w := range x.Waits {
			_, isOpen := open[w]
			ok = ok && !isOpen
		}
		if ok {
			out = append(out, x)
		}
	}
	return out
}

func writeAtomic(path, text string) error {
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, []byte(text), 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}
