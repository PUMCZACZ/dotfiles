#!/usr/bin/env python3
"""Run with Obsidian open, or pass --closed after quitting the app."""
import subprocess
import sys


def frontmost():
    return subprocess.check_output([
        "osascript", "-e",
        'tell application "System Events" to get name of first application process whose frontmost is true',
    ], text=True).strip()


before = frontmost()
result = subprocess.run(
    ["obsidian", "vault=Manager", "vault", "info=name"],
    capture_output=True, text=True, timeout=5,
)
if "--closed" in sys.argv:
    assert result.returncode == 1, result
    assert "open -g" in result.stderr, result.stderr
else:
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Manager", result.stdout
assert frontmost() == before, "CLI stole application focus"
print("OK: CLI response and unchanged application focus")
