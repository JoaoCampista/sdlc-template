#!/usr/bin/env python3
"""Conservative workflow guard, not a shell sandbox. See docs/hooks.md."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/sdd'))
from sdd import ROOT, code_reason
import harness

LONG_RUN = ('Rodada longa com a saída num pipe sem tee esconde o progresso: grave a saída inteira num arquivo, '
            'CMD > .sdd/ARQ.log 2>&1 (em segundo plano) ou CMD 2>&1 | tee .sdd/ARQ.log | grep …; o status se conta a qualquer hora no arquivo.')
STATE_FILES = ('.sdd/roles', '.sdd/infra-applied', '.sdd/harness', '.sdd/governance-head', '.sdd/check-verdict', '.sdd/governance-ack.log',
               '.sdd/infra-ack.log', '.sdd/auto-aprovado.log', '.sdd/infra-check-seen', '.sdd/stop-seen')
WRITES = re.compile(r'>|\b(tee|cp|mv|rm|rmdir|sed|ln|install|rsync|touch|dd|truncate)\b')
PROTECTED = re.compile(r'\.claude/(hooks|settings|harness\.json|deploy-stage\.json|agents/spec-reviewer)|scripts/sdd|\.github|\.codex|\.sdd/(?!active-spec)', re.I)
RAW_DENY = [
    (re.compile(r'(SDD_ALLOW_TRIVIAL|CLAUDE_PROJECT_DIR)='), 'O agente não redefine escapes ou a raiz usada pelos guards.'),
    (re.compile(r'--no-ver|core\.hooksPath|\bgit\b.*\bcommit\b.*\s-n(\s|$)'), 'Não contorne os hooks Git.'),
    (re.compile(r'\bgit\b.*\badd\b.*\s(-A|--all|-u|-f|--force|\.|:/)(\s|$)'), 'Stage por caminhos explícitos, sem -f/-A/--all/-u; confira o índice antes do commit.'),
]
# Programs that write project files without a redirection: generators, package managers that change the manifest and
# formatters that rewrite. A heuristic list, like the rest of this guard; the project extends it in harness.json
# (writers). What only reads or runs (test, build, install from the lockfile) is not here.
PACKAGE = {'create', 'init', 'install', 'i', 'add', 'remove', 'rm', 'uninstall', 'un', 'update', 'up', 'upgrade', 'dedupe', 'link', 'pkg', 'version', 'import'}
# Global options that take a value and come before the subcommand (monorepo forms): the value is not the subcommand.
VALUE_OPTIONS = {'--prefix', '-C', '-w', '--workspace', '--dir', '--filter', '-F', '--cwd', '--manifest-path', '--project', '--directory'}
LOCKED = {'--frozen-lockfile', '--immutable', '--locked', '--frozen'}
SUB_WRITERS = {
    'npm': PACKAGE, 'pnpm': PACKAGE, 'yarn': PACKAGE, 'bun': PACKAGE,
    'cargo': {'new', 'init', 'add', 'remove', 'rm', 'fmt', 'fix', 'update', 'generate'},
    'go': {'get', 'fmt', 'generate', 'mod', 'work'},
    'dotnet': {'new', 'add', 'remove', 'format'},
    'poetry': {'new', 'init', 'add', 'remove', 'update', 'lock'}, 'uv': {'init', 'add', 'remove', 'lock'},
    'composer': {'init', 'require', 'remove', 'update', 'create-project'},
    'bundle': {'init', 'add', 'remove', 'update', 'lock'},
    'rails': {'new', 'generate', 'g', 'destroy', 'd'}, 'django-admin': {'startproject', 'startapp'},
    'biome': {'format', 'check', 'lint'}, 'ruff': {'format', 'check'},
}
FLAG_WRITERS = {'prettier': {'--write', '-w'}, 'eslint': {'--fix'}, 'stylelint': {'--fix'}, 'biome': {'--write', '--fix', '--apply'},
                'ruff': {'--fix'}, 'gofmt': {'-w'}, 'tsc': {'--init'}, 'rubocop': {'-a', '-A', '--autocorrect', '--autocorrect-all'},
                'swift-format': {'-i', '--in-place'}, 'clang-format': {'-i'}}
CHECK_FLAGS = {'--check', '--check-only', '--diff', '--dry-run', '--list-different', '-l'}
REWRITERS = {'black', 'isort', 'rustfmt', 'autopep8', 'standardrb'}  # rewrite unless asked only to check
RUNNERS = {'npx': 0, 'bunx': 0, 'uvx': 0, 'pnpx': 0, 'corepack': 0, 'npm': ('exec', 'x'), 'pnpm': ('dlx', 'exec'), 'yarn': ('dlx', 'exec'), 'bun': ('x',), 'pipx': ('run',)}
GENERATORS = re.compile(r'^(@[\w.-]+/)?(create-[\w.-]+|degit|tiged|giget|cookiecutter|copier|plop|hygen|yo)(@.*)?$|codemod', re.I)


def writer(executable, args, depth=0):
    """The name of what writes project files, or ''. Conservative both ways: unknown programs are not accused here."""
    name = executable.lower()
    words, skip = [], False
    for arg in args:  # drop the value of a global option, so "npm --prefix web install x" still reads "install"
        if skip:
            skip = False
            continue
        skip = arg in VALUE_OPTIONS
        words.append(arg)
    args = words
    plain = [a for a in args if not a.startswith('-')]
    if name == 'yarn' and plain[:1] == ['workspace'] and len(plain) > 2:
        plain = plain[2:]  # yarn workspace NAME add x
    flags = {a.split('=', 1)[0] for a in args if a.startswith('-')}
    try:
        extra = harness.config()['writers']
    except ValueError:
        extra = []
    for tokens in extra:
        if name == tokens[0].lower() and plain[:len(tokens) - 1] == tokens[1:]:
            return ' '.join(tokens)
    runner = RUNNERS.get(name)
    inner = None
    if runner == 0:
        inner = plain
    elif runner and plain and plain[0] in runner:
        inner = plain[1:]
    if inner is not None:
        if not inner or depth > 2:
            return ''
        if GENERATORS.search(inner[0]) or (inner[1:2] and inner[1] in ('new', 'create', 'init', 'generate')):
            return f'{name} {inner[0]}'  # a generator by name, or any tool asked to create a project
        start = args.index(inner[0])
        # A scoped package (@scope/tool@1) runs the tool of its last segment.
        tool = inner[0].rsplit('/', 1)[-1].split('@', 1)[0] or inner[0]
        found = writer(tool, args[start + 1:], depth + 1)
        return f'{name} {found}' if found else ''
    if name in REWRITERS:
        return '' if flags & CHECK_FLAGS else name
    if name in FLAG_WRITERS and flags & FLAG_WRITERS[name]:
        return f'{name} {sorted(flags & FLAG_WRITERS[name])[0]}'
    subs = SUB_WRITERS.get(name)
    if name == 'npm' and plain[:2] == ['audit', 'fix']:
        return 'npm audit fix'
    if subs and plain and plain[0] in subs:
        sub = plain[0]
        if '--dry-run' in flags:
            return ''
        if name in ('biome', 'ruff'):
            # format rewrites unless only checking; check and lint write only with a fix flag (handled above)
            return f'{name} {sub}' if sub == 'format' and not flags & CHECK_FLAGS else ''
        if sub in ('install', 'i') and (flags & LOCKED or len(plain) == 1):
            return ''  # from the lockfile or the bare install of what the manifest already declares: no new dependency
        if name == 'go' and sub in ('mod', 'work') and plain[1:2] and plain[1] in ('verify', 'graph', 'why', 'download'):
            return ''
        return f'{name} {sub}'
    return ''


RAW_HOLD = re.compile(r'reset\s.*--hard|\bgit\b.*\bclean\b|\bpush\b.*(--force|\s-f(\s|$))|\b(DROP|TRUNCATE|DELETE\s+FROM|FLUSHALL|FLUSHDB)\b|--volumes|\sprune\b|\bdown\b.*\s-v(\s|$)', re.I)


def decision(action, reason, hold=False):
    """hold marks what stays with the human: in the development stage it is denied instead of asked."""
    return dict(hookSpecificOutput=dict(hookEventName='PreToolUse', permissionDecision=action, permissionDecisionReason=reason), hold=hold)


def action_of(result):
    return result['hookSpecificOutput']['permissionDecision'] if result else None


def stronger(pending, result):
    """Keep the ask that stays with the human over one that the development stage lets through."""
    if result is None or (pending is not None and pending.get('hold') and not result.get('hold')):
        return pending
    return result


def opaque(reason, command):
    """A construct the guard cannot read. What it hides must not turn a deny or a hold into a plain ask: the raw text
    is searched for the same families, conservatively (a mention is enough)."""
    for pattern, message in RAW_DENY:
        if pattern.search(command): return decision('deny', message)
    # A redirection to a descriptor or to /dev/null writes no file.
    writes = WRITES.search(re.sub(r'\d*>&\d|[0-9&]*>>?\s*/dev/(null|stderr|stdout)', '', command))
    hold = bool(RAW_HOLD.search(command) or (writes and PROTECTED.search(command)) or (writes and code_reason()))
    return decision('ask', reason + (' O texto cita operação destrutiva, enforcement ou escrita sem spec ativa.' if hold else ''), hold=hold)


def classify(raw, cwd):
    if not isinstance(raw, str) or not raw or any(ord(char) < 32 for char in raw):
        raise ValueError('caminho ausente ou inválido')
    path = Path(raw).expanduser()
    path = (cwd / path).resolve() if not path.is_absolute() else path.resolve()
    # Python versions differ on non-strict resolve of cycles: unresolved links are never an allow.
    if any(candidate.is_symlink() for candidate in (path, *path.parents)):
        raise ValueError('symlink não resolvido ou cíclico')
    try:
        rel = path.relative_to(ROOT).as_posix()
    except ValueError:
        # An edit in a sibling worktree must use its own session/state, not borrow this spec.
        existing = path if path.is_dir() else path.parent
        while not existing.exists(): existing = existing.parent
        def common(root):
            result = subprocess.run(['git', '-C', str(root), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
            return Path(result.stdout.strip()).resolve() if result.returncode == 0 else None
        own = common(ROOT)
        if own is not None and common(existing) == own:
            return 'other-worktree', path
        return 'outside', path
    low = rel.lower()
    if low == '.specs/index.json': return 'generated', path
    if low == '.git' or low.startswith('.git/'): return 'git', path
    if low == '.claude/deploy-stage.json': return 'stage', path
    if any(low == item or low.startswith(item + '/') for item in STATE_FILES): return 'state', path
    # A parent folder of the enforcement is the enforcement: removing or moving it takes the hooks along.
    if low in ('.', '.claude', '.claude/agents', 'scripts', '.sdd'): return 'harness', path
    if (low.startswith(('.claude/hooks/', 'scripts/sdd/', '.github/', '.codex/')) or low in ('.claude/hooks', 'scripts/sdd', '.github', '.codex')
            or low in ('.claude/harness.json', '.claude/agents/spec-reviewer.md') or re.match(r'^\.claude/settings[^/]*\.json$', low)):
        return 'harness', path
    if low.startswith(('.specs/', '.sdd/', 'docs/')) or low.endswith('.md') or low == '.gitignore':
        return 'free', path
    return 'code', path


def edit_path(raw, cwd, agent='', shell=False):
    kind, path = classify(raw, cwd)
    if kind in ('generated', 'git'):
        return decision('deny', 'Arquivo gerado/controlado: use scripts/sdd/spec-index.sh ou os comandos Git apropriados.')
    if kind == 'other-worktree':
        return decision('deny', 'Use a sessão e a spec ativa da worktree de destino.')
    if kind == 'state':
        return decision('deny', 'Marcas, vereditos e registros de .sdd são escritos só pelos scripts do harness (pedido que rodou, apply, make check, ack com motivo).')
    if kind in ('harness', 'stage'):
        if agent:
            return decision('deny', 'Enforcement do método: só a sessão principal o edita, nunca um subagente nem outro cliente (AGENTS.md, Regra 10). Devolva a mudança no relatório.')
        if kind == 'stage':
            return decision('ask', 'Trocar o estágio muda o que o guard pergunta: é decisão do humano (AGENTS.md, Regra 9).', hold=True)
        if shell:
            return decision('ask', 'Enforcement só pela ferramenta Edit/Write da sessão principal, nunca pelo shell (AGENTS.md, Regra 9).', hold=True)
        if harness.stage() != 'desenvolvimento':
            return decision('ask', 'Mudança no enforcement: confira escopo autorizado, diff e testes de regressão; a permissão do runtime pode exigir confirmação.')
        return None
    if kind == 'code':
        reason = code_reason()
        if reason: return decision('deny', reason)
    return None


def long_runs():
    try:
        return set(harness.config()['long_runs'])
    except ValueError:
        return set(harness.DEFAULTS['long_runs'])


def bash_guard(command, cwd, depth=0, agent=''):
    if not isinstance(command, str) or not command.strip(): raise ValueError('comando ausente')
    if depth > 4: return opaque('Comando aninhado: revisar manualmente.', command)
    if '#' in command and '\n' in command:
        return opaque('Comentários em comando multilinha: revisar limites e efeitos; shlex não preserva essa estrutura.', command)
    # shlex does not evaluate variables, substitutions, heredocs or shell programs.
    if any(marker in command for marker in ('$(', '`', '<<', '${', '<(', '>(')):
        return opaque('Expansão, heredoc ou substituição: o guard não interpreta; revisar o comando e seus efeitos.', command)
    lexer = shlex.shlex(command, posix=True, punctuation_chars=';&|<>\n')
    lexer.whitespace = ' \t\r'  # preserve command boundaries on newlines
    lexer.wordchars += '@%+:,'  # a scoped package (@scope/tool) is one word, not a token of its own
    tokens = list(lexer)
    pieces, part = [], []  # each piece: (words, the separator that follows it)
    for token in tokens:
        if token and set(token) <= set(';&|\n'):
            if part: pieces.append((part, token)); part = []
        else: part.append(token)
    if part: pieces.append((part, ''))
    pending = None
    long_targets = long_runs()
    for index, (words, separator) in enumerate(pieces):
        # Deal with redirections before dropping assignment prefixes.
        for i, token in enumerate(words):
            if token in ('>', '>>', '>|', '>&', '&>', '&>>') and i + 1 < len(words):
                if words[i + 1].isdigit() or words[i + 1] in ('/dev/null', '/dev/stderr', '/dev/stdout'): continue
                result = edit_path(words[i + 1], cwd, agent, shell=True)
                if action_of(result) == 'deny': return result
                pending = stronger(pending, result)
        if any(re.match(r'(?:SDD_ALLOW_TRIVIAL|CLAUDE_PROJECT_DIR)=', word) for word in words):
            return decision('deny', 'O agente não redefine escapes ou a raiz usada pelos guards.')
        while words and re.match(r'^\w+=', words[0]): words = words[1:]
        if not words: continue
        executable = Path(words[0]).name
        args = words[1:]
        if executable == 'cd':
            if len(args) != 1 or '$' in args[0]: return stronger(pending, opaque('cd dinâmico: revisar destino.', command))
            cwd = (cwd / Path(args[0]).expanduser()).resolve()
            continue
        if executable in ('make', 'gmake') and separator in ('|', '|&') and any(arg in long_targets for arg in args):
            # The whole output goes to a file only when the very next command is tee with a file argument.
            following = pieces[index + 1][0] if index + 1 < len(pieces) else []
            operands = []
            for arg in following[1:]:
                if arg in ('>', '>>', '>&', '&>', '<'): break
                if not arg.startswith('-') and not arg.isdigit() and not arg.startswith('/dev/'): operands.append(arg)
            if not (following and Path(following[0]).name == 'tee' and operands):
                return decision('deny', LONG_RUN)
        if executable in ('env', 'command', 'nice', 'sudo', 'xargs', 'eval', 'exec', 'source', '.'):
            return stronger(pending, opaque('Wrapper ou execução indireta: revisar comando efetivo; não usar para contornar guards.', command))
        if executable in ('bash', 'sh', 'zsh') and '-c' in args:
            pos = args.index('-c')
            if pos + 1 >= len(args): raise ValueError('shell -c sem programa')
            result = bash_guard(args[pos + 1], cwd, depth + 1, agent)
            if action_of(result) == 'deny': return result
            pending = stronger(pending, result)
        elif executable in ('python', 'python3', 'ruby', 'node', 'perl', 'bash', 'sh', 'zsh'):
            if agent and args and re.fullmatch(r'(\./)?scripts/sdd/(governance|infra)-sync\.sh', args[0]) and any(a in ('ack', 'mark') for a in args[1:]):
                return decision('deny', 'O "conferido" e a marca de apply são da sessão principal, nunca de um subagente (AGENTS.md, Regra 12).')
            trusted = args and (args[0] in ('scripts/setup.sh', 'scripts/doctor.sh') or re.fullmatch(r'scripts/sdd/[A-Za-z0-9-]+\.sh', args[0])) and cwd == ROOT
            if not trusted: pending = stronger(pending, decision('ask', 'Programa opaco ao guard: revisar script e destinos antes de executar.'))
        if executable == 'git':
            joined = ' '.join(args)
            if 'core.hooksPath' in joined or any(a.startswith('--no-ver') for a in args) or ('commit' in args and '-n' in args):
                return decision('deny', 'Não contorne os hooks Git.')
            if 'add' in args and any(a in ('-A', '--all', '.', ':/', '-u', '-f', '--force') for a in args):
                return decision('deny', 'Stage por caminhos explícitos, sem -f/-A/--all/-u; confira o índice antes do commit.')
            if ('reset' in args and '--hard' in args) or 'clean' in args or ('push' in args and any(a.startswith('--force') or a == '-f' for a in args)):
                return decision('ask', 'Operação Git destrutiva: requer escopo explícito autorizado pelo humano.', hold=True)
            if any(a in ('apply', 'checkout', 'restore', 'rebase', 'merge') for a in args):
                pending = stronger(pending, decision('ask', 'Operação altera a árvore: conferir spec, arquivos locais e autorização.'))
        if executable in ('docker', 'podman') and any(a in ('--volumes', '-v', 'prune') for a in args):
            return decision('ask', 'Remoção de volumes ou dados de contêiner: confirme o alvo e a autorização existente.', hold=True)
        if executable in ('rm', 'rmdir'):
            pending = stronger(pending, decision('ask', 'Remoção potencialmente destrutiva: confirme o alvo e a autorização existente.'))
        if executable in ('psql', 'mysql', 'redis-cli', 'docker', 'podman') and re.search(r'\b(DROP|TRUNCATE|DELETE\s+FROM|FLUSHALL|FLUSHDB)\b', command, re.I):
            return decision('ask', 'Operação sobre dados: revisar destino real e autorização antes de executar.', hold=True)
        writes = writer(executable, args)
        if writes:
            # Judged where it runs: outside the repository it is not this project's code, like a shell write there.
            place = classify(str(cwd), cwd)[0]
            if place == 'other-worktree':
                return decision('deny', 'Use a sessão e a spec ativa da worktree de destino.')
            reason = code_reason() if place != 'outside' else ''
            if reason: return decision('deny', f'{reason} ({writes} escreve arquivos do projeto.)')
        paths = []
        plain = [a for a in args if not a.startswith('-')]
        if executable in ('touch', 'mkdir', 'tee', 'rm', 'rmdir'): paths = plain
        elif executable in ('cp', 'install', 'ln', 'rsync') and plain: paths = plain[-1:]
        elif executable == 'mv': paths = plain
        elif executable == 'sed' and any(a.startswith('-i') for a in args): paths = plain[-1:]
        elif executable == 'dd': paths = [a[3:] for a in args if a.startswith('of=')]
        elif executable in ('curl', 'sort'):
            for i, arg in enumerate(args[:-1]):
                if arg in ('-o', '--output'): paths.append(args[i + 1])
        for path in paths:
            if '$' in path or '*' in path or '?' in path:
                pending = stronger(pending, decision('ask', 'Destino dinâmico: revisar caminho efetivo.'))
                continue
            result = edit_path(path, cwd, agent, shell=True)
            if action_of(result) == 'deny': return result
            pending = stronger(pending, result)
    return pending


def by_stage(result, command, cwd, agent):
    """Outside development every ask reaches the human. In development nothing waits for the human: what stays with
    them is denied with the reason, and the rest passes and leaves a line in .sdd/auto-aprovado.log."""
    if action_of(result) != 'ask' or harness.stage() != 'desenvolvimento':
        return result
    reason = result['hookSpecificOutput']['permissionDecisionReason']
    if result.get('hold'):
        return decision('deny', reason + ' No estágio de desenvolvimento o guard não pergunta: siga sem este passo e deixe o pedido ao humano no relatório.')
    try:
        if harness.STATE.is_dir():
            with open(harness.AUTO_LOG, 'a', encoding='utf-8') as handle:
                # Never the command: its text may carry a credential that no mask recognizes. Only which program ran.
                program = next((Path(word).name for word in command.split() if '=' not in word), '?')
                handle.write('\t'.join([harness.stamp(), agent or 'principal', str(cwd), harness.mask(program)[:40], harness.mask(reason)]) + '\n')
    except OSError:
        pass
    return None


def main():
    payload = json.load(sys.stdin)
    if not isinstance(payload, dict) or not isinstance(payload.get('tool_input'), dict): raise ValueError('entrada inválida')
    cwd = Path(payload.get('cwd', str(ROOT))).resolve()
    # A subagent (or another client translated by an adapter) carries agent_id or agent_type; each field on its own.
    agent = next((str(payload[key]) for key in ('agent_id', 'agent_type') if payload.get(key) not in (None, '')), '')
    mode = sys.argv[1]
    if mode == 'bash':
        command = payload['tool_input'].get('command')
        if payload.get('tool_name') == 'Monitor' and command is None and isinstance(payload['tool_input'].get('ws'), dict):
            print('{}')  # a Monitor that only watches a socket runs no shell: nothing for this guard to read
            return
        result = by_stage(bash_guard(command, cwd, agent=agent), command, cwd, agent)
    else:
        key = 'notebook_path' if payload.get('tool_name') == 'NotebookEdit' else 'file_path'
        result = edit_path(payload['tool_input'].get(key), cwd, agent)
    if result: result = dict(hookSpecificOutput=result['hookSpecificOutput'])
    print(json.dumps(result or {}))


if __name__ == '__main__':
    try: main()
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print(f'Guard SDD: entrada/estado inválido; ferramenta bloqueada: {exc}', file=sys.stderr)
        sys.exit(2)
