#!/usr/bin/env python3
"""Post-edit adapter: runs the project's own commands (.claude/harness.json, post_edit) on the edited code file.

It never blocks: the edit already happened. A failure, a timeout or a missing program goes back to the agent as
context. Free files (specs, docs), the enforcement and anything outside the repository never trigger a command.
"""
from fnmatch import fnmatch
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

from guard import ROOT, classify
import harness

BUDGET = 120  # seconds for all commands of one edit, below the timeout of the hook in the settings


def tail(output):
    """The last lines of the tool, which carry the summary, line by line and with credentials hidden."""
    lines = []
    for line in output.strip().splitlines()[-15:]:
        line = re.sub(r'(?i)\b(senha|password|passwd|token|secret|api[_-]?key|authorization)\b(\s*[=:]\s*)\S+', r'\1\2SEGREDO?', line)
        line = re.sub(r'[0-9]{12}', 'CONTA', line)
        lines.append(re.sub(r'[A-Za-z0-9+_=-]{32,}', 'SEGREDO?', line)[:300])
    return '\n'.join(lines)[-1500:]


def run(command, limit):
    """Its own process group, so a timeout takes the children along instead of leaving them writing the file."""
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                               text=True, errors='replace', start_new_session=True)
    try:
        output, _ = process.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
        process.communicate()
        raise
    return process.returncode, output


def problems(raw):
    entries = harness.config()['post_edit']
    if not entries:
        return []  # inert without configuration, whatever the input
    payload = json.loads(raw)
    if not isinstance(payload, dict) or not isinstance(payload.get('tool_input'), dict):
        raise ValueError('entrada inválida')
    kind, path = classify(payload['tool_input'].get('file_path'), Path(payload.get('cwd', str(ROOT))).resolve())
    if kind != 'code' or not path.is_file():
        return []
    rel = './' + path.relative_to(ROOT).as_posix()  # never read as an option by the tool
    shown = rel[2:]
    found, started = [], time.monotonic()
    for entry in entries:
        if not any(fnmatch(shown, pattern) for pattern in entry['match']):
            continue
        left = BUDGET - (time.monotonic() - started)
        if left <= 1:
            found.append(f"{entry['name']}: não rodou, o teto de {BUDGET} s desta edição acabou")
            continue
        limit = min(entry.get('timeout', 30), left)
        command = [rel if word == '{file}' else word.replace('{file}', rel) for word in entry['run']]
        try:
            code, output = run(command, limit)
        except subprocess.TimeoutExpired:
            found.append(f"{entry['name']}: passou do teto de {int(limit)} s em {shown}")
            continue
        except OSError as exc:
            found.append(f"{entry['name']}: o comando não rodou ({type(exc).__name__}); confira .claude/harness.json")
            continue
        if code:
            found.append(f"{entry['name']} saiu com {code} em {shown}:\n{tail(output)}")
    return found


if __name__ == '__main__':
    try:
        found = problems(sys.stdin.read())
    except (ValueError, OSError, KeyError, TypeError) as exc:
        found = [f'adaptador pós-edição não conferiu a edição: {exc}']
    if found:
        text = 'Pós-edição (aviso, a edição ficou gravada): ' + '\n'.join(found)
        print(json.dumps(dict(hookSpecificOutput=dict(hookEventName='PostToolUse', additionalContext=text)), ensure_ascii=False))
    else:
        print('{}')
