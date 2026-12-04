#!/usr/bin/env python3
"""Deterministic SDD plumbing. Standard library only; never executes product commands."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get('CLAUDE_PROJECT_DIR', Path(__file__).resolve().parents[2])).resolve()
ID = re.compile(r'(?:F|C)-[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*')


def git(*args, root=ROOT, data=None):
    return subprocess.run(['git', '-C', str(root), *args], input=data, capture_output=True, check=True).stdout


def frontmatter(path):
    lines = Path(path).read_text().splitlines()
    if not lines or lines[0] != '---' or '---' not in lines[1:]:
        raise ValueError(f'{path}: frontmatter ausente ou não terminado')
    result = {}
    for line in lines[1:lines[1:].index('---') + 1]:
        match = re.match(r'^([a-z_]+):\s*(.*?)\s*$', line)
        if match:
            key, value = match.groups()
            if key in result:
                raise ValueError(f'{path}: campo duplicado {key}')
            result[key] = value.strip('"\'')
    return result


def sha(data):
    return hashlib.sha256(data.replace(b'\r', b'')).hexdigest()


def catalog(root=ROOT):
    artifacts, hashes = [], {}
    paths = sorted((root / '.specs').rglob('*.md'), key=lambda p: p.relative_to(root).as_posix().encode())
    for path in paths:
        if '_TEMPLATE' in path.parts or 'postmortems' in path.parts or path.name in ('_TEMPLATE.md', 'ADR-000-template.md', 'README.md'):
            continue
        if path.is_symlink() or root not in path.resolve().parents:
            raise ValueError(f'spec fora da árvore: {path}')
        fm = frontmatter(path)
        for key in ('id', 'kind', 'status'):
            if not fm.get(key):
                raise ValueError(f'{path}: falta {key}')
        if fm['status'] not in {'draft', 'in_review', 'approved', 'deprecated', 'accepted', 'superseded'}:
            raise ValueError(f"status inválido: {fm['status']}")
        if fm['id'] in hashes:
            raise ValueError(f"duplicate_id: {fm['id']}")
        artifacts.append(dict(id=fm['id'], path=path.relative_to(root).as_posix(), kind=fm['kind'], status=fm['status']))
        hashes[fm['id']] = sha(path.read_bytes())
    return dict(artifacts=artifacts, hashes=hashes)


def index():
    target = ROOT / '.specs/index.json'
    entries = catalog()
    lint([ROOT / item['path'] for item in entries['artifacts']])
    content = (json.dumps(entries, ensure_ascii=False, indent=2) + '\n').encode()
    if target.exists() and target.read_bytes() == content:
        print('index: sem mudança')
        return
    if target.is_symlink():
        raise ValueError('index.json não pode ser symlink')
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        name = Path(temp.name)
        temp.write(content)
    try:
        name.chmod(0o644)
        name.replace(target)
    finally:
        name.unlink(missing_ok=True)
    print('index: atualizado')


def drift():
    stored = json.loads((ROOT / '.specs/index.json').read_text())
    expected = catalog()
    if stored != expected:
        raise ValueError('spec-drift: índice divergente (conteúdo, inclusão, remoção ou metadados); rode make sdd e versione specs + índice juntos')
    print(f"spec-drift: OK ({len(expected['artifacts'])} artefatos)")


def active(root=ROOT):
    path = root / '.sdd/active-spec'
    if not path.exists():
        return ''
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith('#'):
            if not ID.fullmatch(line):
                raise ValueError('ID inválido em .sdd/active-spec')
            return line
    return ''


def spec_path(identifier, root=ROOT):
    if not ID.fullmatch(identifier):
        raise ValueError('ID de spec inválido')
    for folder in ('features', 'components'):
        path = root / '.specs' / folder / identifier / 'spec.md'
        if path.is_file():
            return path
    raise ValueError(f'spec ativa inexistente: {identifier}')


def code_reason(root=ROOT):
    if os.environ.get('SDD_ALLOW_TRIVIAL') == '1':
        return ''
    identifier = active(root)
    if not identifier:
        return 'Spec antes de código: nenhuma spec ativa. /spec-new → G1 → .sdd/active-spec.'
    spec = spec_path(identifier, root)
    fm = frontmatter(spec)
    if fm.get('id') != identifier or fm.get('status') not in ('in_review', 'approved'):
        return f'{identifier}: código exige id correspondente e status in_review ou approved.'
    return ''


def snapshot(tree, destination):
    """Materialize tracked regular files only; never follow a staged symlink."""
    for record in git('ls-tree', '-rz', tree).split(b'\0'):
        if not record:
            continue
        meta, raw_path = record.split(b'\t', 1)
        mode, kind, oid = meta.decode().split()
        rel = Path(os.fsdecode(raw_path))
        if rel.is_absolute() or '..' in rel.parts:
            raise ValueError('caminho inválido no Git')
        if mode == '120000' or kind != 'blob':
            if rel.parts[0] in ('.specs', 'scripts'):
                raise ValueError(f'validação não segue symlink/submódulo: {rel}')
            continue
        path = destination / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(git('cat-file', 'blob', oid))
        path.chmod(0o755 if mode == '100755' else 0o644)


def validate_tree(tree):
    with tempfile.TemporaryDirectory(prefix='sdd-stage-') as temp:
        root = Path(temp)
        snapshot(tree, root)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(root), PYTHONDONTWRITEBYTECODE='1')
        for script in ('spec-lint-all.sh', 'spec-drift.sh'):
            subprocess.run(['bash', str(root / 'scripts/sdd' / script)], cwd=root, env=env, check=True)


def precommit():
    validate_tree(git('write-tree').decode().strip())


def prepare(message, source=''):
    if source in ('merge', 'squash'):
        return
    identifier = active()
    if not identifier:
        return
    content = None
    for kind in ('features', 'components'):
        path = f'.specs/{kind}/{identifier}/spec.md'
        try:
            content = git('show', ':' + path)
            break
        except subprocess.CalledProcessError:
            continue
    if content is None:
        raise ValueError('spec ativa ausente do stage; não é possível vincular o commit')
    target = Path(message)
    # Replace only the managed hash, preserving user Refs such as task and AC IDs.
    lines = target.read_text().splitlines()
    refs = [line for line in lines if line.startswith('Refs:')]
    body = [line for line in lines if not line.startswith(('Spec-Hash:', 'Refs:'))]
    if not any(identifier in line.split() for line in refs):
        refs.append(f'Refs: {identifier}')
    trailers = refs + [f'Spec-Hash: sha256:{sha(content)}']
    target.write_text('\n'.join(body).rstrip() + '\n\n' + '\n'.join(trailers) + '\n')


def prepush():
    # The stdin protocol names the actual commits being sent, not the working tree.
    seen = set()
    for line in sys.stdin:
        fields = line.split()
        if len(fields) != 4:
            raise ValueError('pre-push: protocolo inválido')
        _, local_oid, _, remote_oid = fields
        if set(local_oid) == {'0'} or local_oid in seen:
            continue
        seen.add(local_oid)
        validate_tree(local_oid)
        # Code that cites a task goes up with that feature's tasks.md (Regra 12.8). A new ref: commits no remote has.
        import harness
        import sync
        if sync.task_sync('--novos' if set(remote_oid) == {'0'} else remote_oid, local_oid):
            # An unreadable configuration raises here: the push is refused, never let through by omission.
            if harness.config()['modes']['tasks'] == 'bloqueia':
                raise ValueError('pre-push: o status das tasks não acompanha o código que sobe')
            print('pre-push (aviso): o status das tasks não acompanha o código que sobe; atualize o tasks.md no próximo commit.', file=sys.stderr)


def install_hooks():
    result = subprocess.run(['git', '-C', str(ROOT), 'config', '--get', 'core.hooksPath'], capture_output=True)
    if result.returncode not in (0, 1):
        raise ValueError('não foi possível ler core.hooksPath')
    if result.returncode == 0:
        raise ValueError('core.hooksPath configurado: integre os hooks existentes; setup não o altera')
    hookdir = Path(os.fsdecode(git('rev-parse', '--git-path', 'hooks')).strip())
    if not hookdir.is_absolute():
        hookdir = ROOT / hookdir
    pairs = {'commit-msg': 'git-commit-msg.sh', 'prepare-commit-msg': 'git-prepare-commit-msg.sh', 'pre-commit': 'git-pre-commit.sh', 'pre-push': 'git-pre-push.sh'}
    generated = {}
    for hook, script in pairs.items():
        path = hookdir / hook
        body = f'#!/usr/bin/env bash\n# sdd-template managed hook\nR=$(git rev-parse --show-toplevel) || exit 1\nexport CLAUDE_PROJECT_DIR="$R"\nexec bash "$R/scripts/sdd/git-hook-run.sh" {hook} {script} "$@"\n'
        if path.exists() or path.is_symlink():
            old = path.read_text()
            legacy = '#!/usr/bin/env bash\nR=$(git rev-parse --show-toplevel)\nexec bash "$R/scripts/sdd/'
            legacy_scripts = set(pairs.values()) | {'spec-drift.sh'}
            is_legacy = any(old == legacy + name + '" "$@"\n' for name in legacy_scripts)
            if path.is_symlink() or ('# sdd-template managed hook' not in old and not is_legacy):
                raise ValueError(f'hook preexistente preservado: {path}; integre-o explicitamente')
        generated[path] = body
    hookdir.mkdir(parents=True, exist_ok=True)
    for path, body in generated.items():
        path.write_text(body)
        path.chmod(0o755)
    print('git hooks instalados (inclui worktrees)')


def session():
    print('## Estado SDD')
    try:
        identifier = active()
        print('- Feature ativa: ' + (identifier or 'NENHUMA'))
        reason = code_reason()
        if reason:
            print('- ' + reason)
        if identifier:
            print('- A spec ativa só cobre as ACs dela; encerrou a tarefa, limpe .sdd/active-spec.')
            for pm in (ROOT / '.specs/postmortems').glob('PM-*.md'):
                if frontmatter(pm).get('parent') == identifier and 'feature-close' in pm.read_text():
                    print('- ATENÇÃO: spec ativa já tem postmortem de fechamento.')
            spec_text = spec_path(identifier).read_text()
            section = spec_text.split('## NEEDS_CLARIFICATION', 1)[-1].split('\n## ', 1)[0].splitlines()
            opened = sum(1 for line in section if line.startswith('- ') and line.strip() not in ('- nenhum', '- none'))
            print(f"- {identifier}: {len(re.findall(r'^- [*][*]AC-', spec_text, re.M))} ACs · {opened} NEEDS_CLARIFICATION aberta(s)")
        session_environment()
        if frontmatter(ROOT / '.specs/product/product-spec.md').get('bootstrap') == 'pending':
            print('- BOOTSTRAP PENDENTE: definir produto e stack; tooling não é o produto.')
        if os.environ.get('SDD_ALLOW_TRIVIAL') == '1':
            print('- ATENÇÃO: SDD_ALLOW_TRIVIAL=1; sessão excepcional iniciada pelo humano.')
        for local in (ROOT / '.claude/settings.local.json', ROOT / '.claude/settings.json'):
            if local.exists() and json.loads(local.read_text()).get('env', {}).get('SDD_ALLOW_TRIVIAL'):
                print('- ATENÇÃO: escape definido em settings; conferir com o humano.')
        local = ROOT / '.claude/settings.local.json'
        if local.exists():
            keys = [key for key in ('env', 'hooks', 'disableAllHooks', 'permissions') if key in json.loads(local.read_text())]
            if keys:
                print(f"- ATENÇÃO: .claude/settings.local.json (fora do Git) define: {', '.join(keys)}. Pode desligar hooks, liberar permissões ou ligar escapes; confira com o humano antes de editar código.")
        try:
            drift()
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            print('- PENDENTE: ' + str(exc))  # a drift must not hide the other records below
        session_records()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print('- PENDENTE: ' + str(exc))
    print('- Execute make doctor para conferir dependências e instalação. /sdd-status não prova disparo automático dos hooks.')
    print('- No Codex/outros clientes, AGENTS.md e Git continuam válidos; estes hooks são do Claude Code.')


def session_environment():
    """Clone setup, Git surprises and the stage. Fast: no build, service or network here."""
    inside = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--git-path', 'hooks'], capture_output=True, text=True)
    missing = []
    if inside.returncode != 0:
        missing.append('repositório git')
    else:
        hooks = Path(inside.stdout.strip())
        if not ((hooks if hooks.is_absolute() else ROOT / hooks) / 'commit-msg').exists():
            missing.append('git hooks')
        tracked = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '--error-unmatch', 'AGENTS.md'], capture_output=True)
        if (ROOT / 'AGENTS.md').exists() and tracked.returncode != 0:
            print('- ÁRVORE FORA DO GIT: o esqueleto ainda não foi commitado. Não commite feature por cima nem limpe a árvore: o commit inicial é do humano.')
        remotes = subprocess.run(['git', '-C', str(ROOT), 'remote'], capture_output=True, text=True).stdout.split()
        for name in ('template', 'upstream'):
            if name in remotes:
                print(f"- Remoto '{name}': se for a base do template, nunca publique o produto nele; o destino é o origin.")
    if not (ROOT / '.specs/index.json').exists():
        missing.append('.specs/index.json')
    if missing:
        print(f"- SETUP PENDENTE: falta {', '.join(missing)}. Rode make setup (idempotente e só local).")
    import harness
    if harness.stage() == 'desenvolvimento':
        print('- Estágio: DESENVOLVIMENTO (.claude/deploy-stage.json): o guard Bash não pergunta nada; o irreversível vem negado com o motivo e o resto passa e fica em .sdd/auto-aprovado.log. Trocar o estágio pede o humano.')
    else:
        print('- Estágio: beta (padrão): o que o guard não avalia pede o humano.')
    print('- make check: ' + harness.describe()[0] + '.')


def session_records():
    """Upper documents, applied IaC, the last day of the harness and live counts (never fixed in a document)."""
    import harness
    import sync
    for line in sync.governance_report() + sync.role_report() + sync.infra_report():
        print(line)
    # What the end-of-turn checks have open and no line above already says (upper documents since the mark, the
    # reconciliation count): a warning that only the human saw must reach the agent of the next session too.
    for line in sync.pending():
        if line.startswith(('Governança', 'Documentos de cima', 'Reconciliação', 'Testes da')) or 'commits seguidos' in line:
            print('- Pendente: ' + line)
    summary = harness.build_report(24)
    if summary['rodadas']:
        decisions = summary['por_decisao']
        print(f"- Harness (24 h): {summary['rodadas']} rodadas, {summary['intervencoes']} intervenções ({decisions.get('deny', 0)} negações, {decisions.get('block', 0)} bloqueios), {summary['insistencia']} insistência(s) — make harness.")
    specs = ROOT / '.specs'
    count = lambda folder, pattern: sum(1 for path in (specs / folder).glob(pattern) if '_TEMPLATE' not in path.name and 'ADR-000' not in path.name)
    print(f"- Contagens: {count('features', 'F-*')} features · {count('components', 'C-*')} componentes · {count('adr', 'ADR-*.md')} ADRs · {count('design-system', 'DS-*.md')} design-system · {count('postmortems', 'PM-*.md')} postmortems")
    names = sorted(path.stem for path in (specs / 'design-system').glob('DS-*.md'))
    if names:
        print(f"- Design System: {' '.join(names)} — leia o aplicável antes de criar módulo, teste, nome ou erro novo.")


def stop(payload):
    if not isinstance(payload.get('stop_hook_active', False), bool):
        raise ValueError('stop_hook_active deve ser booleano')
    import harness
    problems = []
    try:
        if json.loads((ROOT / '.specs/index.json').read_text()) != catalog():
            problems.append(('drift', 'DRIFT: rode make sdd, confira e versione as specs e o índice juntos.'))
    except (ValueError, OSError) as exc:
        problems.append(('drift', 'DRIFT: ' + str(exc)))
    import sync
    count = sync.reconciliation_count() if has_head() else 0
    if count >= 3:
        problems.append(('reconciliacao', f'GATILHO 12.1: {count} commits consecutivos sem specs na última hora; reconcilie antes de encerrar.'))
    try:
        problems += [('testes', text) for text in sync.test_pending()]
    except (ValueError, OSError) as exc:
        # What could not be checked is never only a warning: its own key always blocks, once.
        problems.append(('testes-erro', f'TESTES DA SPEC ATIVA NÃO CONFERIDOS: {exc} — confira .sdd/active-spec e a spec que ele aponta.'))
    harness.stop_answer(payload, problems, ('drift', 'reconciliacao', 'testes', 'testes-erro'))


def has_head():
    return subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--verify', '-q', 'HEAD'], capture_output=True).returncode == 0


AC_LINE = re.compile(r'^- \*\*(AC-[0-9]+[a-z]?)\.\*\* (.+)$', re.M)
# What an assertion looks like across the common test libraries. A heuristic of form: it tells an empty or
# placeholder file from a test, never whether the test proves the behaviour.
ASSERTION = re.compile(
    r'\bassert\w*\b|\bexpect\w*\s*\(|\.should\b|\bshould\w*\s*[({]|\bshould(Be|Equal|Not|Have|Throw|Contain|Match)\w*'
    r'|\bverify\w*\s*\(|\bXCT[A-Z]\w*\s*\(|#(expect|require)\b|\bt\.(Error|Fatal|Fail)\w*\s*\(|\.to[A-Z]\w*\s*\('
    r'|\braises\b|\bfail\w*\s*\(|\brequire\.\w+\s*\(|\brefute\w*\b|\(is\s|^\s*\[\[?\s|\btest\s+["$!-]|^\s*>>>\s', re.I | re.M)
# A line that is only a comment holds no assertion: a reminder such as "TODO: assert" is not a test.
COMMENT = re.compile(r'^\s*(#(?!\s*(expect|require)\b)|//|--|;|\*|/\*|<!--).*$', re.M)
TEST_BYTES = 2_000_000  # what is read of a test file: a larger one is read up to here, never whole


def test_path(raw):
    """The file of an @test: a case suffix (file::case, file#L10, file:12) and closing punctuation are not the path."""
    return re.sub(r':\d+$', '', raw.split('::', 1)[0].split('#', 1)[0]).rstrip(',.;')


def cites(ac, text):
    """AC-2, AC_2 or ac2 as a word of its own: a function name cannot carry the hyphen, and AC-2 is not AC-20 or TAC-2."""
    number = re.fullmatch(r'AC-([0-9]+)([a-z]?)', ac)
    return bool(re.search(r'(?<![A-Za-z0-9-])AC[-_]?' + number.group(1) + number.group(2) + r'(?![0-9a-z])', text, re.I))


def asserts(text):
    """An assertion of a common test library, or one of the project's own (harness.json, assertions), outside comments."""
    code = COMMENT.sub('', text)
    if ASSERTION.search(code):
        return True
    try:
        import harness
        extra = harness.config()['assertions']
    except (ValueError, OSError):
        extra = []  # an unreadable configuration leaves the built-in list, never an open door
    return any(re.search(pattern, code, re.M) for pattern in extra)


ANY_AC = re.compile(r'(?<![A-Za-z0-9-])AC[-_]?([0-9]{1,6})([a-z]?)(?![0-9a-z])', re.I)
# An AC that speaks of what goes wrong or of a bound; a spec with none describes only the happy path.
LIMIT = re.compile(
    r'\berros?\b|inv[áa]lid|recus|negad|\bnega\b|falh|limite|rejeit|\bduplicad|repetid|expir|ausente|vazi[oa]|nunca|\bn[ãa]o\b|\bsem\b'
    r'|bloque|imped|proib|m[áa]xim|m[íi]nim|exced|indispon|incorret|timeout'
    r'|\berrors?\b|\bfail(?:s|ed|ure|ures)?\b|invalid|reject|refus|\bden(?:y|ies|ied)\b|wrong|empty|\bmissing\b|never|nothing|\bnot\b|cannot|\bblock|exceed|forbid|at most'
    r'|\b(?:responde|devolve|status|c[óo]digo|returns?|code)\s+[45][0-9]{2}\b', re.I)
# The states every screen has; a design that skips one leaves the builder to invent it.
STATES = (('carregamento', r'carreg|loading'), ('vazio', r'vazi[oa]|empty'), ('erro', r'erro|falh|error'))
TEST_REF = re.compile(r'@test:([^ )`]+)')


def read_test(target):
    with open(target, 'rb') as handle:
        return handle.read(TEST_BYTES).decode('utf-8', 'replace')


def test_key(raw, root=ROOT):
    """The test file as one name however the spec spells it (./tests/a.py, tests//a.py); None outside the project."""
    target = (root / test_path(raw)).resolve()
    return target.relative_to(root).as_posix() if root in target.parents else None


def ac_blocks(content):
    """Each AC with its continuation lines and sub-items, up to the next AC or the next section."""
    section = content.split('## Acceptance Criteria', 1)[-1].split('\n## ', 1)[0]
    return re.split(r'(?m)^(?=- \*\*AC-[0-9]+[a-z]?\.\*\* )', section)[1:]


def known_acs(root=ROOT):
    """For each test file, every AC of every feature and component spec that points at it: a test may name any AC
    of its spec, and a file two specs point at is a stranger to neither. Read once per lint run, not once per spec."""
    owners = {}
    for folder in ('features', 'components'):
        for path in sorted((root / '.specs' / folder).rglob('*.md')):
            if '_TEMPLATE' in path.parts:
                continue
            try:
                content = path.read_text()
            except (OSError, UnicodeDecodeError):
                continue
            found = AC_LINE.findall(content)
            every = {ac for ac, _ in found}
            for _, body in found:
                for raw in TEST_REF.findall(body):
                    key = test_key(raw, root)
                    if key:
                        owners.setdefault(key, set()).update(every)
    return owners


def stray_acs(content, root=ROOT, owners=None):
    """ACs a test names that no spec pointing at that test has (R8): a mistyped label or a spec left behind.
    Returns (test path, sorted ids). Form only, like the rest: a fixture string that looks like an AC counts, and
    a label borrowed from an AC that does exist is not seen here."""
    owners = known_acs(root) if owners is None else owners
    lines = AC_LINE.findall(content)
    every = {ac for ac, _ in lines}
    mine = {}
    for _, body in lines:
        for raw in TEST_REF.findall(body):
            key = test_key(raw, root)
            if key:
                mine.setdefault(key, test_path(raw))
    found = []
    for key, shown in sorted(mine.items()):
        target = root / key
        if not target.is_file():
            continue
        try:
            text = read_test(target)
        except OSError:
            continue
        known = every | owners.get(key, set())
        cited = {(number.lstrip('0') or '0', suffix.lower()) for number, suffix in ANY_AC.findall(text)}
        strays = [f'AC-{number}{suffix}' for number, suffix in sorted(cited, key=lambda ac: (len(ac[0]), ac)) if f'AC-{number}{suffix}' not in known]
        if strays:
            found.append((shown, strays))
    return found


def missing_states(content):
    """States the 'Estado por estado' section of a design names in no table row, list item or sub-heading (R9).
    The guidance paragraph of the template and the header of each table do not count; 'não se aplica' in a row
    or an item is an answer."""
    section = content.split('## Estado por estado', 1)[-1].split('\n## ', 1)[0]
    lines = [line.strip() for line in section.splitlines()]
    rule = lambda line: bool(re.fullmatch(r'[\s|:-]*-[\s|:-]*', line))
    kept = []
    for position, line in enumerate(lines):
        if line.startswith('|'):
            header = position + 1 < len(lines) and rule(lines[position + 1])
            if not rule(line) and not header:
                kept.append(line)
        elif re.match(r'(?:[-*+]|[0-9]+[.)])\s+\S|#{3,}\s+\S', line):
            kept.append(line)
    text = '\n'.join(kept)
    return [name for name, pattern in STATES if not re.search(pattern, text, re.I)]


def ac_evidence(content, root=ROOT):
    """What the test of each AC lacks as evidence: (ac, test path, rule, what is missing). The file must exist (R5),
    name the AC (R6) and hold an assertion (R7). Form only: nothing here says the test proves the behaviour.
    A path outside the project is refused elsewhere and skipped here."""
    found = []
    for ac, body in AC_LINE.findall(content):
        for raw in re.findall(r'@test:([^ )`]+)', body):
            test = test_path(raw)
            target = (root / test).resolve()
            if root not in target.parents:
                continue
            if not target.is_file():
                found.append((ac, test, 'R5', '@test não existe'))
                continue
            try:
                text = read_test(target)
            except OSError:
                found.append((ac, test, 'R5', '@test ilegível'))
                continue
            if not cites(ac, text):
                found.append((ac, test, 'R6', f'o teste não cita {ac}'))
            if not asserts(text):
                found.append((ac, test, 'R7', 'teste sem asserção'))
    return found


def lint(paths):
    errors, warnings = [], []
    owners = None  # the ACs every test answers for: read once, when the first spec in review asks
    for raw in paths:
        path = Path(raw)
        if '_TEMPLATE' in path.parts or path.name in ('_TEMPLATE.md', 'ADR-000-template.md', 'README.md'):
            continue
        try:
            fm = frontmatter(path)
            content = path.read_text()
            def require(ok, message):
                if not ok: errors.append(f'{path}: {message}')
            for key in ('id', 'kind', 'title', 'parent', 'version', 'status', 'last_updated'):
                require(fm.get(key), f'R1 falta {key}')
            kind, status = fm.get('kind'), fm.get('status')
            valid = {'adr': ('in_review', 'accepted', 'superseded', 'deprecated'), 'postmortem': ('draft', 'approved', 'corrected')}.get(kind, ('draft', 'in_review', 'approved', 'deprecated'))
            require(status in valid, 'R1 status inválido')
            require(re.fullmatch(r'(F|C|PROD|CONST|ADR|PLAN|TASKS|RISK|PM|DS|DESIGN)-[A-Za-z0-9]+([-_][A-Za-z0-9]+)*', fm.get('id', '')), 'R1 id inválido')
            require(re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', fm.get('version', '')), 'R1 semver inválido')
            require(not re.search(r'<[^<>]*(?: |:|YYYY|DOMINIO|NOME|Título|Tema|slug|path|time|nomes?|papel|ação|valor|explícito|contrato|alternativa|delta|link|lição|escopo|data|descrição|kind|erro|…)[^<>]*>', content), 'R1 placeholder não preenchido')
            sections = {
                'feature_spec': ['WHAT/HOW', 'User Stories', 'Acceptance Criteria', 'NFRs', 'NEEDS_CLARIFICATION'],
                'component_spec': ['WHAT/HOW', 'User Stories', 'Acceptance Criteria', 'NFRs', 'NEEDS_CLARIFICATION'],
                'adr': ['Contexto', 'Decisão', 'Consequências', 'Alternativas consideradas', 'Riscos', 'Fences contra regressão', 'Revisões'],
                'design_system_spec': ['Escopo', 'Regras', 'Enforcement', 'Exemplos canônicos', 'Anti-padrões', 'Changelog'],
                'design': ['Referências', 'Estado por estado', 'Diferenças conhecidas', 'Lacunas', 'Conferência visual'],
                'postmortem': ['§1', '§2', '§3', '§4', '§5', '§6', '§7'],
                'plan': [], 'tasks': [], 'risks': [], 'constitution': [], 'product_spec': [],
            }
            require(kind in sections, 'R1 kind desconhecido')
            for section in sections.get(kind, []):
                require(re.search(r'^## ' + re.escape(section) + r'(?:[ .—]|$)', content, re.M), f'R2 falta seção {section}')
            if kind in ('feature_spec', 'component_spec'):
                acs = AC_LINE.findall(content)
                require(acs, 'R3 nenhuma AC')
                require(len({ac for ac, _ in acs}) == len(acs), 'R3 AC duplicada')
                for ac, body in acs:
                    tests = re.findall(r'@test:([^ )`]+)', body)
                    require(tests, f'R3 {ac} sem @test')
                    for test in tests:
                        target = (ROOT / test_path(test)).resolve()
                        require(ROOT in target.parents, 'R5 @test fora do projeto')
                # The test is evidence, not only a path. The test is code too and is born after the G1, so the lack
                # is refused only at approved; in review it is pointed out at every edit, in one line.
                lacking = ac_evidence(content)
                if status == 'approved':
                    for ac, test, rule, what in lacking:
                        errors.append(f'{path}: {rule} {what}: {test}' if rule == 'R5' else f'{path}: {rule} {ac}: {what}: {test}')
                elif status == 'in_review' and lacking:
                    listed = '; '.join(f'{ac} ({rule} {what}: {test})' for ac, test, rule, what in lacking[:6])
                    warnings.append(f'AVISO [R5] {path}: {len(lacking)} lacuna(s) na evidência de teste, que o approved recusa: {listed}')
                # Depth of the spec, pointed out while it can still change (in review); heuristics, so never a refusal:
                # what they cannot read is said as a warning, not raised.
                if status == 'in_review':
                    try:
                        if owners is None:
                            owners = known_acs()
                        strays = stray_acs(content, owners=owners)
                        if strays:
                            listed = '; '.join(f'{test} ({", ".join(ids[:6])})' for test, ids in strays[:6])
                            warnings.append(f'AVISO [R8] {path}: teste cita AC que nenhuma spec que o aponta tem (rótulo errado ou spec desatualizada; comportamento testado sem AC é lacuna da spec): {listed}')
                        if not any(LIMIT.search(TEST_REF.sub('', block)) for block in ac_blocks(content)):
                            warnings.append(f'AVISO [R10] {path}: nenhuma AC fala de erro, recusa ou limite; só o caminho feliz está descrito')
                    except Exception as exc:  # noqa: BLE001 - an advisory check never fails the lint
                        warnings.append(f'AVISO [R8] {path}: a profundidade não pôde ser conferida ({type(exc).__name__}); nada é recusado por isso')
                section = content.split('## NEEDS_CLARIFICATION', 1)[-1].split('\n## ', 1)[0]
                needs_open = not all(line.strip() in ('', '- nenhum', '- none') for line in section.splitlines())
                if status == 'approved':
                    require(not needs_open, 'R4 NEEDS_CLARIFICATION aberto')
                elif status == 'in_review' and needs_open:
                    # Pointed out at every edit, not only at the end: the approval will refuse it.
                    warnings.append(f'AVISO [R4] {path}: NEEDS_CLARIFICATION aberto numa spec in_review; trate durante a feature')
            if kind == 'design':
                require(fm.get('applicable') in ('true', 'false'), 'R1 design exige applicable: true|false')
                require(fm.get('parent', '').startswith(('F-', 'C-')), 'R1 design deve referenciar feature/componente')
                # While the design can still change; after its acceptance it is late, as for the spec.
                if fm.get('applicable') == 'true' and status in ('draft', 'in_review'):
                    absent = missing_states(content)
                    if absent:
                        warnings.append(f'AVISO [R9] {path}: Estado por estado sem linha para: {", ".join(absent)}; descreva o estado numa linha da tabela ou num item de lista, ou escreva ali "não se aplica" com o motivo')
            if kind == 'tasks':
                rows = [line for line in content.splitlines() if re.match(r'^\| T-[0-9]+ \|', line)]
                require(rows, 'R3 tasks sem tarefas')
                for row in rows: require(re.search(r'AC-[0-9]+', row), 'R3 task sem AC')
            if kind == 'design_system_spec':
                rules = re.findall(r'^\d+\. \*\*(R[0-9]+)', content, re.M)
                require(rules, 'R2 DS sem regras')
                for rule in rules: require(re.search(r'^\| ' + rule + r' \|', content, re.M), f'R2 {rule} sem enforcement')
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
    if errors: raise ValueError('\n'.join(errors))
    for warning in warnings: print(warning)
    print('spec-lint: OK')


def main():
    command, *args = sys.argv[1:]
    if command == 'lint': lint(args)
    elif command == 'index': index()
    elif command == 'drift': drift()
    elif command == 'pre-commit': precommit()
    elif command == 'prepare': prepare(*args[:2])
    elif command == 'pre-push': prepush()
    elif command == 'install': install_hooks()
    elif command == 'session': session()
    elif command == 'stop':
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict): raise ValueError('entrada deve ser objeto JSON')
        stop(payload)
    else: raise ValueError('comando desconhecido')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f'SDD: {exc}', file=sys.stderr)
        sys.exit(2 if sys.argv[1] in ('stop',) else 1)
