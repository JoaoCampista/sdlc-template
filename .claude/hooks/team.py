#!/usr/bin/env python3
"""Stop checks that keep records in step with the work, the role mark, and the guards around subagents.

Stop hooks print exactly one JSON object; diagnostics go to stderr. An internal error never allows: exit 2.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/sdd'))
from sdd import ROOT  # noqa: E402
import harness  # noqa: E402
import sync  # noqa: E402

STATE = ROOT / '.sdd'
ERRORS = (ValueError, OSError, subprocess.CalledProcessError)


def deny(reason):
    print(json.dumps(dict(hookSpecificOutput=dict(hookEventName='PreToolUse', permissionDecision='deny', permissionDecisionReason=reason))))


def caller(payload):
    """Non-empty for a subagent: each field on its own, so an empty agent_id never masks a valid agent_type."""
    return next((str(payload[key]) for key in ('agent_id', 'agent_type') if payload.get(key) not in (None, '')), '')


def answer(payload, kind, problems, unchecked=False):
    """One kind of finding per hook (a mode of harness.json: blocks or warns). What could not be checked is never a
    warning: it blocks under its own key, once, so the agent is not held in a loop."""
    key = kind + '-erro' if unchecked else kind
    harness.stop_answer(payload, [(key, text) for text in problems], (kind, kind + '-erro'))


def stop_governance(payload):
    tip = sync.head()
    if not tip:
        return answer(payload, 'governanca', [])
    todo = 'atualize o product-spec (subagente produto), a Constitution (com o G2 do humano) ou trate a clarificação, ou registre "conferido, nada a mudar" com bash scripts/sdd/governance-sync.sh ack MOTIVO'
    start = 'make setup inicia a marca no HEAD de um clone sem ela (rode depois do primeiro commit)'
    mark_file = STATE / 'governance-head'
    mark = sync.read_mark(mark_file)
    if mark is None:
        return answer(payload, 'governanca', [f'GOVERNANÇA SEM REGISTRO: não há .sdd/governance-head — {start}; com pendência, {todo}.'])
    if not sync.valid_mark(mark, tip):
        # A mark outside the history (a rebase, a force push) leaves the check blind: never only a warning.
        return answer(payload, 'governanca', [f'GOVERNANÇA COM REGISTRO INVÁLIDO: .sdd/governance-head não é um commit do histórico do HEAD — {todo}.'], unchecked=True)
    try:
        findings = sync.governance_check(mark)
    except ERRORS as exc:
        return answer(payload, 'governanca', [f'GOVERNANÇA NÃO CONFERIDA: {exc} — {todo}.'], unchecked=True)
    if findings:
        return answer(payload, 'governanca', [f"DOCUMENTOS DE CIMA ATRASADOS: {len(findings)} achado(s) desde {mark[:8]} ({'; '.join(findings[:6])}) — {todo}."])
    try:
        mark_file.write_text(tip + '\n')  # nothing pending up to here: the mark advances
    except OSError:
        pass
    answer(payload, 'governanca', [])


def stop_roles(payload):
    if not sync.head():
        return answer(payload, 'papeis', [])
    try:
        findings = sync.role_findings()
    except ERRORS as exc:
        return answer(payload, 'papeis', [f'PAPÉIS NÃO CONFERIDOS: {exc} — corrija .claude/harness.json ou o repositório Git.'], unchecked=True)
    blind = [text for text in findings if 'COM REGISTRO INVÁLIDO' in text]  # the check cannot compare: always blocks
    harness.stop_answer(payload, [('papeis', text) for text in findings if text not in blind] + [('papeis-erro', text) for text in blind], ('papeis', 'papeis-erro'))


def stop_infra(payload):
    if not sync.head():
        return answer(payload, 'infra', [])
    todo = 'rode o plano e o apply da raiz, ou registre "conferido, nada a aplicar" com bash scripts/sdd/infra-sync.sh ack RAIZ MOTIVO'
    try:
        findings = sync.infra_check()
    except ERRORS as exc:
        return answer(payload, 'infra', [f'INFRA NÃO CONFERIDA: {exc} — {todo}.'], unchecked=True)
    # The same findings speak once (harness.stop_answer): only the human clears them (a login, an apply).
    answer(payload, 'infra', [f"INFRA COMMITADA SEM APPLY: {'; '.join(findings[:4])} — {todo}."] if findings else [])


def role_mark(payload):
    """Pre/PostToolUse of Agent, Task and SendMessage. Never blocks and never decides.

    The hooks of one event run in parallel, so the PreToolUse cannot know whether another guard denied the call: it
    keeps the HEAD of the request per tool_use_id, and only the PostToolUse (which runs when the tool ran) turns it
    into the mark. Only the main session moves marks.
    """
    try:
        if caller(payload):
            return
        roles = harness.config()['roles']
        tool, tool_input = payload.get('tool_name'), payload.get('tool_input') if isinstance(payload.get('tool_input'), dict) else {}
        call = str(payload.get('tool_use_id') or '')
        post = payload.get('hook_event_name') == 'PostToolUse'
        if not re.fullmatch(r'[A-Za-z0-9_-]+', call):
            return
        role = None
        if tool in ('Agent', 'Task') and tool_input.get('subagent_type') in roles:
            role = tool_input['subagent_type']
        elif tool == 'SendMessage' and re.fullmatch(r'[0-9a-f]+', str(tool_input.get('to') or '')):
            for name in roles:  # a role agent that is being continued
                try:
                    known = sync.role_file(name, 'ids').read_text().split()
                except OSError:
                    known = []
                if tool_input['to'] in known:
                    role = name
        if role is None:
            return
        pending = sync.role_file(role, 'pending') / call
        if not post:
            tip = sync.head()
            if tip:
                pending.parent.mkdir(parents=True, exist_ok=True)
                pending.write_text(tip + '\n')
            return
        if pending.is_file() and pending.stat().st_size:
            pending.replace(sync.role_file(role, 'head'))
        if tool in ('Agent', 'Task'):
            found = re.search(r'agent_?[iI]d"?:? *"?([0-9a-f]{8,})', json.dumps(payload.get('tool_response')))
            if found:
                with open(sync.role_file(role, 'ids'), 'a') as handle:
                    handle.write(found.group(1) + '\n')
    except ERRORS + (TypeError, KeyError):
        pass  # a mark that was not written only leaves the old one, and the Stop asks again


def prompt_reminder(payload):
    """UserPromptSubmit: what is pending goes to the agent with every prompt, so a warning is not read once and lost.
    Never blocks and never fails the prompt: any error is one line of context."""
    try:
        lines = [] if caller(payload) else sync.pending()
    except ERRORS + (TypeError, KeyError) as exc:
        lines = [f'pendências não conferidas: {exc}']
    if not lines:
        print('{}')
        return
    text = ('SDD, pendências abertas (aviso; trate no mesmo marco ou diga ao humano por que não): ' + ' | '.join(lines))[:1800]
    print(json.dumps(dict(hookSpecificOutput=dict(hookEventName='UserPromptSubmit', additionalContext=text)), ensure_ascii=False))


def message_guard(payload):
    if caller(payload) and str((payload.get('tool_input') or {}).get('to', '')) != 'main':
        return deny('Subagente só manda mensagem à sessão principal: use "to": "main". Outra sessão, o auditor, o humano e outro subagente ficam fora (AGENTS.md, Regra 10, "O time"); o que for para eles vai no relatório final ou numa mensagem à sessão principal, que repassa.')
    print('{}')


def inside_repo(path):
    if path == ROOT or ROOT in path.parents:
        return True
    for candidate in (path, *path.parents):
        try:
            if candidate.exists() and os.path.samefile(candidate, ROOT):
                return True  # another name of the same folder (case-insensitive volume, alias)
        except OSError:
            return True
    return False


def reviewer_guard(payload, mode):
    """The reviewer only reads: Edit/Write pass only in its memory (.md) and in the mutation copy outside the repository."""
    agent = str(payload.get('agent_type') or '')
    if mode == 'settings':
        if agent != 'spec-reviewer':
            return print('{}')  # outside the reviewer the pre-edit guard decides
    elif mode != '':
        raise ValueError(f'modo desconhecido: {mode}')
    memory = ROOT / '.claude/agent-memory-local/spec-reviewer'

    def refuse(reason):
        deny(f'O spec-reviewer só lê (AGENTS.md, Regra 10): {reason} Escreva só na sua memória ({memory}/, arquivo .md) ou na cópia de mutação, em SCRATCHPAD/spec-reviewer/. O conserto vai no relatório.')

    key = {'Edit': 'file_path', 'Write': 'file_path', 'MultiEdit': 'file_path', 'NotebookEdit': 'notebook_path'}.get(payload.get('tool_name'))
    if key is None:
        return refuse(f"a ferramenta {payload.get('tool_name')!r} não é das quatro que este guard conhece.")
    raw = (payload.get('tool_input') or {}).get(key)

    def clean(value, label):
        if not isinstance(value, str) or not value or any(ord(char) < 32 or ord(char) == 127 for char in value):
            return f'{label} vazio, que não é texto ou com caractere de controle.'
        if not value.startswith('/'):
            return f'{label} relativo ({value}): use o absoluto.'
        if any(part in ('.', '..') for part in value.split('/')):
            return f'{label} com "." ou ".." ({value}): com symlink no meio, o texto e o disco resolvem diferente.'
        return ''

    problem = clean(raw, 'caminho')
    if problem:
        return refuse(problem)
    real = Path(os.path.realpath(raw))
    if any(candidate.is_symlink() for candidate in (real, *real.parents)):
        return refuse(f'o caminho passa por um symlink que não se resolve ({raw}).')

    def single_link():
        # A hard link writes to the same inode, which may be a repository file, and no path shows it.
        if real.is_file() and real.stat().st_nlink > 1:
            refuse(f'o arquivo tem outro nome no disco (link físico): {real}.')
            return False
        return True

    if memory in real.parents:  # the literal folder: a symlink in its place takes the real path out of the prefix
        if real.suffix.lower() != '.md':
            return refuse(f'na memória só vale arquivo .md ({raw}).')
        return print('{}') if single_link() else None
    scratch = payload.get('scratchpad_dir')
    if scratch:
        problem = clean(scratch, 'scratchpad_dir')
        if problem:
            return refuse(problem)
        zone = Path(os.path.realpath(scratch)) / 'spec-reviewer'
        if zone in real.parents:
            if inside_repo(real):
                return refuse(f'a cópia de mutação cai dentro do repositório ({raw}).')
            return print('{}') if single_link() else None
    refuse(f'{raw} fica fora da sua memória e da cópia de mutação.')


def main():
    mode, *args = sys.argv[1:]
    payload = json.load(sys.stdin)
    if not isinstance(payload, dict):
        raise ValueError('entrada deve ser objeto JSON')
    stops = {'stop-governance': stop_governance, 'stop-roles': stop_roles, 'stop-infra': stop_infra}
    if mode in stops:
        if not isinstance(payload.get('stop_hook_active', False), bool):
            raise ValueError('stop_hook_active deve ser booleano')
        try:
            stops[mode](payload)
        except ERRORS as exc:  # what the check cannot read is accused once, never green by omission
            kind = {'stop-governance': 'governanca', 'stop-roles': 'papeis', 'stop-infra': 'infra'}[mode]
            answer(payload, kind, [f'TRAVA NÃO CONFERIDA ({mode}): {exc} — conserte o repositório Git ou a configuração e pare de novo.'], unchecked=True)
    elif mode == 'role-mark':
        role_mark(payload)
    elif mode == 'prompt-reminder':
        prompt_reminder(payload)
    elif mode == 'message-guard':
        message_guard(payload)
    elif mode == 'reviewer-guard':
        reviewer_guard(payload, args[0] if args else '')
    else:
        raise ValueError('modo desconhecido')


if __name__ == '__main__':
    try:
        main()
    except ERRORS + (TypeError, KeyError, IndexError) as exc:
        if sys.argv[1:2] == ['role-mark']:
            sys.exit(0)  # the mark never blocks a tool
        print(f'Hook SDD: entrada/estado inválido; bloqueado: {exc}', file=sys.stderr)
        sys.exit(2)
