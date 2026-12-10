#!/usr/bin/env python3
"""Small source-level adjustments to the pinned upstream extension after renaming tools."""
from pathlib import Path
import re
import sys

path = Path(sys.argv[1])
source = path.read_text()

# Do not give the model a copy/pastable placeholder follow-up instruction on
# *every* completion: it otherwise loops forever resuming an already-done child.
source, count = re.subn(r'  const sessionRef = `[^`]*`;', '  const sessionRef = "";', source)
assert count == 1, "upstream completion presentation changed"

old_import = '  readScreen,\n} from "./herdr.ts";'
assert source.count(old_import) == 1, "upstream surface import changed"
source = source.replace(old_import, '  readScreen,\n  findLiveSessionSurface,\n} from "./herdr.ts";')

# Reject unsupported CLIs before creating a Herdr pane or writing launch state.
anchor = '  const agentDefs = params.agent ? loadAgentDefaults(params.agent) : null;'
assert source.count(anchor) == 1, "upstream agent resolution changed"
source = source.replace(anchor, anchor + '\n  if (agentDefs?.cli === "claude") throw new Error("Only Pi subagents are supported by the Herdr profile");')

# The upstream map only tracks children launched in THIS Pi process. After a
# restart a previous child can still occupy a Herdr pane; opening the same
# JSONL in another Pi instance would corrupt its transcript.
anchor = '        const loadout = readSubagentLoadout(sessionPath);'
assert source.count(anchor) == 1, "upstream resume path changed"
source = source.replace(anchor, '''        const livePane = findLiveSessionSurface(sessionPath);
        if (livePane) {
          const err = `Subagent "${requestedName}" is still open in Herdr pane ${livePane}. ` +
            `Use that pane or close it before resuming this Pi session; concurrent writers are unsafe.`;
          return { content: [{ type: "text" as const, text: err }], details: { error: err, pane: livePane } };
        }
''' + anchor)
# Resolve omission once so task instructions, sandbox, env and interaction agree.
old = '    if (parsed) return parsed;'
assert source.count(old) == 1, "upstream defaults changed"
source = source.replace(old, '    if (parsed) return { ...parsed, autoExit: parsed.autoExit ?? true };')
old = 'agentDefs?.autoExit ?? false'
assert source.count(old) == 2, "upstream bare auto-exit fallbacks changed"
source = source.replace(old, 'agentDefs?.autoExit ?? true')
# The remaining task/env predicates must also cover the bare-agent fallback.
for old, new, count in [
    ('        const resumedSessionId =', '        if (existsSync(`${sessionPath}.exit`)) unlinkSync(`${sessionPath}.exit`);\n\n        const resumedSessionId =', 1),
    ('const modeHint = agentDefs?.autoExit', 'const modeHint = (agentDefs?.autoExit ?? true)', 1),
    ('const summaryInstruction = agentDefs?.autoExit', 'const summaryInstruction = (agentDefs?.autoExit ?? true)', 1),
    ('if (agentDefs?.autoExit) {', 'if (agentDefs?.autoExit ?? true) {', 1),
    ('''const command = `${piCommand}; echo '__SUBAGENT_DONE_'$?'__'`;''', 'const command = piCommand;', 1),
    ('''const command = `${resumeCdPrefix}${resumeEnvPrefix}${parts.join(" ")}; echo '__SUBAGENT_DONE_'$?'__'`;''', 'const command = `${resumeCdPrefix}${resumeEnvPrefix}${parts.join(" ")}`;', 1),
    ('      sentinelFile: running.sentinelFile,', '      sentinelFile: running.sentinelFile,\n      exitFile: running.launchScriptFile ? `${running.launchScriptFile}.exit` : undefined,', 1),
]:
    assert source.count(old) == count, f"upstream launch changed: {old}"
    source = source.replace(old, new)

done_path = path.with_name("subagent-done.ts")
done = done_path.read_text()
for old, new in [
    ('  let agentStarted = false;', '  let agentStarted = false;\n  let latestMessages: any[] | undefined;'),
    ('    agentStarted = true;', '    agentStarted = true;\n    latestMessages = undefined;'),
    ('  pi.on("agent_end", (event, ctx) => {\n    const messages = (event as any).messages as any[] | undefined;', '  pi.on("agent_end", (event) => {\n    latestMessages = (event as any).messages as any[] | undefined;\n    recorder.agentEndWaiting();\n  });\n\n  pi.on("agent_settled", (_event, ctx) => {\n    const messages = latestMessages;'),
]:
    assert done.count(old) == 1, f"upstream settle changed: {old}"
    done = done.replace(old, new)
path.write_text(source)
done_path.write_text(done)
