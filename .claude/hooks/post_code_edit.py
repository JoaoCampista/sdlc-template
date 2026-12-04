#!/usr/bin/env python3
"""Post-edit adapter: runs the project's own commands (.claude/harness.json, post_edit) on the edited code file.

It never blocks: the edit already happened. A failure, a timeout or a missing program goes back to the agent as
context. Free files (specs, docs), the enforcement and anything outside the repository never trigger a command.
"""
from fnmatch import fnmatch
import json
from pathlib import Path
import subprocess
import sys
import time

from guard import ROOT, classify
import harness

BUDGET = 120  # seconds for all commands of one edit, below the timeout of the hook in the settings


def problems(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get('tool_input'), dict):
        raise ValueError('entrada inválida')
    entries = harness.config()['post_edit']
    if not entries:
        return []
    key = 'notebook_path' if payload.get('tool_name') == 'NotebookEdit' else 'file_path'
    kind, path = classify(payload['tool_input'].get(key), Path(payload.get('cwd', str(ROOT))).resolve())
    if kind != 'code' or not path.is_file():
        return []
    rel = path.relative_to(ROOT).as_posix()
    found, started = [], time.monotonic()
    for entry in entries:
        if not any(fnmatch(rel, pattern) for pattern in entry['match']):
            continue
        left = BUDGET - (time.monotonic() - started)
        if left <= 1:
            found.append(f"{entry['name']}: não rodou, o teto de {BUDGET} s desta edição acabou")
            continue
        limit = min(entry.get('timeout', 30), left)
        command = [rel if word == '{file}' else word.replace('{file}', rel) for word in entry['run']]
        try:
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=limit, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            found.append(f"{entry['name']}: passou do teto de {int(limit)} s em {rel}")
            continue
        except OSError as exc:
            found.append(f"{entry['name']}: o comando não rodou ({type(exc).__name__}); confira .claude/harness.json")
            continue
        if result.returncode:
            tail = '\n'.join((result.stdout + result.stderr).strip().splitlines()[-15:])
            found.append(f"{entry['name']} saiu com {result.returncode} em {rel}:\n{harness.mask(tail)[:1500]}")
    return found


if __name__ == '__main__':
    try:
        found = problems(json.load(sys.stdin))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        found = [f'adaptador pós-edição não conferiu a edição: {exc}']
    if found:
        text = 'Pós-edição (aviso, a edição ficou gravada): ' + '\n'.join(found)
        print(json.dumps(dict(hookSpecificOutput=dict(hookEventName='PostToolUse', additionalContext=text)), ensure_ascii=False))
    else:
        print('{}')
