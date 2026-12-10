import { test } from "node:test";
import { execFileSync, spawnSync } from "node:child_process";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  isMuxAvailable, shellEscape, createSurface, createSurfaceSplit, sendLongCommand,
  pollForExit, closeSurface, sendCommand,
} from "../packages/agents/interactive-subagents/herdr.ts";

test("mock Herdr: tab arguments, durable exits, wrapped output and API errors", async () => {
  const tmp = mkdtempSync(join(tmpdir(), "pi-herdr-mock-"));
  const saved = { ...process.env };
  const socket = join(tmp, "socket");
  const log = join(tmp, "calls");
  writeFileSync(socket, "");
  writeFileSync(join(tmp, "herdr"), `#!/usr/bin/env node
const fs = require('node:fs');
const args = process.argv.slice(2);
fs.appendFileSync(process.env.MOCK_LOG, JSON.stringify(args)+'\\n');
let result = {pane:{workspace_id:'w-test'}};
if (args[0] === 'tab') result = {root_pane:{pane_id:'w-test:p-child'}};
if (args[1] === 'read') result = {text:'__SU\\nBAGENT_DONE_0__'};
if (process.env.MOCK_ERROR && args[0] !== 'tab' && (!process.env.MOCK_RUN_ERROR || args[1] === 'run')) {
 if (process.env.MOCK_RACE) fs.writeFileSync(process.env.MOCK_RACE, '7\\n');
 if (!process.env.MOCK_STDERR) console.log(JSON.stringify({error:{code:process.env.MOCK_ERROR,message:'mock API error'}}));
} else if (process.env.MOCK_OS_ERROR) { console.error('not JSON'); process.exit(1); }
else if (args[1] !== 'run') console.log(JSON.stringify({result}));
if (process.env.MOCK_STDERR) { console.error(JSON.stringify({error:{code:process.env.MOCK_ERROR,message:'mock API error'}})); process.exit(1); }
`, { mode: 0o700 });
  Object.assign(process.env, { PATH: `${tmp}:${process.env.PATH}`, HERDR_ENV: "1", HERDR_PANE_ID: "w-test:p-parent", HERDR_SOCKET_PATH: socket, MOCK_LOG: log });
  try {
    assert.equal(isMuxAvailable(), true);
    assert.equal(shellEscape("a'b"), "'a'\\''b'");
    assert.throws(() => createSurfaceSplit("ignored", "left"), /cannot split left/);
    assert.equal(createSurface("research name"), "w-test:p-child");
    sendCommand("child", "true");
    const calls = readFileSync(log, "utf8").trim().split("\n").map(JSON.parse);
    assert.deepEqual(calls[1], ["tab", "create", "--workspace", "w-test", "--label", "research name", "--cwd", process.cwd(), "--no-focus"]);
    for (const [command, expected] of [["true", 0], ["exit 7", 7], ["cd /definitely-missing-herdr-test-dir && true", spawnSync("/bin/sh", ["-c", "cd /definitely-missing-herdr-test-dir && true"]).status!]] as const) {
      const script = sendLongCommand("w-test:p-child", command, { scriptPath: join(tmp, `run '${expected}.sh`) });
      try { execFileSync("sh", [script], { stdio: "pipe" }); } catch (error: any) { assert.equal(error.status, expected); }
      assert.equal(readFileSync(`${script}.exit`, "utf8").trim(), String(expected));
      assert.deepEqual(await pollForExit("child", AbortSignal.timeout(1000), { interval: 5, exitFile: `${script}.exit` }), { reason: "done", exitCode: expected });
    }
    const exitFile = join(tmp, "durable.exit");
    const sessionFile = join(tmp, "session");
    writeFileSync(`${sessionFile}.exit`, JSON.stringify({ type: "error", errorMessage: "provider overloaded" }));
    writeFileSync(exitFile, "7\n");
    assert.deepEqual(await pollForExit("child", AbortSignal.timeout(1000), { interval: 5, exitFile, sessionFile }), { reason: "error", exitCode: 7, errorMessage: "provider overloaded" });
    assert.equal(existsSync(`${sessionFile}.exit`), false);
    writeFileSync(exitFile, "0\n");
    assert.deepEqual(await pollForExit("child", AbortSignal.timeout(1000), { interval: 5, exitFile, sessionFile }), { reason: "done", exitCode: 0 });
    rmSync(exitFile);
    process.env.MOCK_ERROR = "pane_not_found";
    closeSurface("child");
    assert.equal((await pollForExit("child", AbortSignal.timeout(1000), { interval: 5, exitFile })).reason, "error");
    process.env.MOCK_RACE = exitFile;
    assert.deepEqual(await pollForExit("child", AbortSignal.timeout(1000), { interval: 5, exitFile }), { reason: "done", exitCode: 7 });
    delete process.env.MOCK_RACE;
    process.env.MOCK_ERROR = "server_error";
    assert.throws(() => closeSurface("child"), /mock API error/);
    process.env.MOCK_STDERR = "1";
    process.env.MOCK_ERROR = "pane_not_found";
    closeSurface("child");
    process.env.MOCK_ERROR = "server_error";
    assert.throws(() => sendLongCommand("child", "true"), /mock API error/);
    delete process.env.MOCK_STDERR;
    process.env.MOCK_RUN_ERROR = "1";
    assert.throws(() => sendCommand("child", "true"), /mock API error/);
    delete process.env.MOCK_RUN_ERROR;
    delete process.env.MOCK_STDERR;
    delete process.env.MOCK_ERROR;
    process.env.MOCK_OS_ERROR = "1";
    assert.throws(() => closeSurface("child"), /Command failed/);
    delete process.env.MOCK_OS_ERROR;
    writeFileSync(exitFile, "not numeric");
    assert.equal((await pollForExit("child", AbortSignal.timeout(1000), { interval: 5, exitFile })).reason, "error");
  } finally {
    for (const key of Object.keys(process.env)) if (!(key in saved)) delete process.env[key];
    Object.assign(process.env, saved);
    rmSync(tmp, { recursive: true, force: true });
  }
});

test("live Herdr: owned full-width tabs, true exits and watcher-independent cleanup", { skip: process.env.HERDR_LIVE_TEST !== "1" }, async () => {
  assert.equal(isMuxAvailable(), true);
  const tmp = mkdtempSync(join(tmpdir(), "pi-herdr-live-"));
  const get = (pane: string) => {
    const result = spawnSync("herdr", ["pane", "get", pane], { encoding: "utf8" });
    return JSON.parse(result.stdout || result.stderr);
  };
  const layout = () => JSON.parse(execFileSync("herdr", ["pane", "layout", "--pane", process.env.HERDR_PANE_ID!], { encoding: "utf8" }));
  const parent = process.env.HERDR_PANE_ID!;
  const before = get(parent).result.pane;
  const geometryBefore = layout();
  const panes: string[] = [];
  try {
    for (let i = 0; i < 4; i++) panes.push(createSurface(`adapter-test-${Date.now()}-${i}`));
    const after = get(parent).result.pane;
    assert.equal(after.focused, before.focused);
    assert.equal(after.tab_id, before.tab_id);
    assert.deepEqual(layout(), geometryBefore);
    const widths = panes.map((pane, i) => {
      const path = join(tmp, `width-${i}`);
      execFileSync("herdr", ["pane", "run", pane, `stty size > ${shellEscape(path)}`]);
      return path;
    });
    await new Promise((r) => setTimeout(r, 1000));
    const sizes = widths.map((path) => readFileSync(path, "utf8").trim());
    assert.equal(new Set(sizes).size, 1);
    assert.ok(Number(sizes[0].split(/\s+/)[1]) > 32);
    for (const [i, code] of [0, 7].entries()) {
      const script = sendLongCommand(panes[i], `exit ${code}`, { scriptPath: join(tmp, `run-${i}.sh`) });
      assert.deepEqual(await pollForExit(panes[i], AbortSignal.timeout(15_000), { interval: 100, exitFile: `${script}.exit` }), { reason: "done", exitCode: code });
    }
    const script = sendLongCommand(panes[2], "true", { scriptPath: join(tmp, "unwatched.sh") });
    await new Promise((r) => setTimeout(r, 1000));
    assert.equal(readFileSync(`${script}.exit`, "utf8").trim(), "0");
    assert.equal(get(panes[2]).error.code, "pane_not_found");
    closeSurface(panes[3]);
    assert.equal((await pollForExit(panes[3], AbortSignal.timeout(2000), { interval: 100, exitFile: join(tmp, "missing.exit") })).reason, "error");
  } finally {
    for (const pane of panes) closeSurface(pane);
    rmSync(tmp, { recursive: true, force: true });
  }
});
