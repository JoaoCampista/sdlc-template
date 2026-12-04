#!/usr/bin/env python3
"""Targeted counterproofs in disposable copies. Run separately from the fast suite."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SOURCE = Path(__file__).resolve().parents[2]
CASES = [
    ('guard removed', '.claude/hooks/guard.py', "reason = code_reason()", "reason = ''", 'test_hooks.Hooks.test_spec_status_missing_invalid_and_valid'),
    ('Stop emits text', 'scripts/sdd/harness.py', "print('{}')", "print('not JSON')", 'test_hooks.Hooks.test_stop_json_drift_and_loop'),
    ('index timestamp', 'scripts/sdd/sdd.py', 'entries = catalog()', "entries = catalog()\n    entries['generated_at'] = __import__('time').time_ns()", 'test_tooling.Tooling.test_index_is_deterministic_and_atomic'),
    ('stage validation removed', 'scripts/sdd/sdd.py', "validate_tree(git('write-tree').decode().strip())", 'pass', 'test_tooling.Tooling.test_commit_validates_staged_content_not_worktree'),
    ('runner does not log', 'scripts/sdd/harness.py', "        record(name, data.decode", "        (lambda *a: None)(name, data.decode", 'test_harness.Harness.test_runner_same_answer_logs_round_and_fails_closed'),
    ('stage never denies', '.claude/hooks/guard.py', "    if result.get('hold'):", "    if False:", 'test_harness.Harness.test_stage_decides_what_asked_the_human'),
    ('subagent edits enforcement', '.claude/hooks/guard.py', "        if agent:\n            return decision('deny', 'Enforcement", "        if False:\n            return decision('deny', 'Enforcement", 'test_team.Team.test_subagent_cannot_edit_enforcement_or_message_others'),
    ('long run in a pipe', '.claude/hooks/guard.py', "                return decision('deny', LONG_RUN)", "                pass", 'test_harness.Harness.test_long_run_in_a_pipe_needs_tee'),
    ('governance finding advances mark', '.claude/hooks/team.py', "    if findings:\n        return answer(payload, 'governanca', [f\"DOCUMENTOS", "    if False:\n        return answer(payload, 'governanca', [f\"DOCUMENTOS", 'test_team.Team.test_governance_blocks_stale_upper_documents'),
    ('role mark on request', '.claude/hooks/team.py', "        if not post:\n            tip = sync.head()\n            if tip:\n                pending.parent.mkdir(parents=True, exist_ok=True)\n                pending.write_text(tip + '\\n')\n            return", "        if not post:\n            tip = sync.head()\n            if tip:\n                sync.role_file(role, 'head').parent.mkdir(parents=True, exist_ok=True)\n                sync.role_file(role, 'head').write_text(tip + '\\n')\n            return", 'test_team.Team.test_role_paths_block_until_the_role_agent_ran'),
    ('reviewer hard link', '.claude/hooks/team.py', "        if real.is_file() and real.stat().st_nlink > 1:", "        if False:", 'test_team.Team.test_reviewer_writes_only_memory_and_mutation_copy'),
    ('message guard', '.claude/hooks/team.py', "    if caller(payload) and str(", "    if False and str(", 'test_team.Team.test_subagent_cannot_edit_enforcement_or_message_others'),
    ('task sync', 'scripts/sdd/sync.py', "            if tasks not in touched:", "            if False:", 'test_team.Team.test_code_that_cites_a_task_goes_up_with_tasks_md'),
    ('opaque construct hides a hold', '.claude/hooks/guard.py', "    return decision('ask', reason + (' O texto cita operação destrutiva, enforcement ou escrita sem spec ativa.' if hold else ''), hold=hold)", "    return decision('ask', reason)", 'test_harness.Harness.test_stage_decides_what_asked_the_human'),
    ('state files are free', '.claude/hooks/guard.py', "    if kind == 'state':", "    if False:", 'test_harness.Harness.test_stage_decides_what_asked_the_human'),
    ('unreadable git is green', 'scripts/sdd/sync.py', "    raise ValueError('o Git não leu o HEAD deste repositório')", "    return ''", 'test_team.Team.test_role_paths_block_until_the_role_agent_ran'),
    ('missing test file is evidence', 'scripts/sdd/sdd.py', "                found.append((ac, test, 'R5', '@test não existe'))\n                continue", "                continue", 'test_tooling.Tooling.test_ac_test_is_checked_as_evidence'),
    ('test that does not name the AC is evidence', 'scripts/sdd/sdd.py', "                found.append((ac, test, 'R6', f'o teste não cita {ac}'))", "                pass", 'test_tooling.Tooling.test_ac_test_is_checked_as_evidence'),
    ('AC-1 matched inside AC-10', 'scripts/sdd/sdd.py', "+ r'(?![0-9a-z])', text, re.I))", "+ r'', text, re.I))", 'test_tooling.Tooling.test_ac_test_is_checked_as_evidence'),
    ('test without assertion is evidence', 'scripts/sdd/sdd.py', "                found.append((ac, test, 'R7', 'teste sem asserção'))", "                pass", 'test_tooling.Tooling.test_ac_test_is_checked_as_evidence'),
    ('approved accepts a lacking test', 'scripts/sdd/sdd.py', "                if status == 'approved':\n                    for ac, test, rule, what in lacking:", "                if False:\n                    for ac, test, rule, what in lacking:", 'test_tooling.Tooling.test_ac_test_is_checked_as_evidence'),
    ('AC-1 matched inside TAC-1', 'scripts/sdd/sdd.py', "r'(?<![A-Za-z0-9-])AC[-_]?'", "r'AC[-_]?'", 'test_tooling.Tooling.test_ac_test_is_checked_as_evidence'),
    ('assertion found in a comment', 'scripts/sdd/sdd.py', "    code = COMMENT.sub('', text)", "    code = text", 'test_tooling.Tooling.test_ac_test_is_checked_as_evidence'),
    ('test file read whole', 'scripts/sdd/sdd.py', "handle.read(TEST_BYTES)", "handle.read()", 'test_tooling.Tooling.test_ac_test_is_checked_as_evidence'),
    ('unreadable active spec only warns', 'scripts/sdd/sdd.py', "problems.append(('testes-erro',", "problems.append(('testes',", 'test_team.Team.test_active_spec_without_test_evidence_is_reminded'),
    ('spec edit warns twice', '.claude/hooks/post_spec_edit.py', "    warnings = list(dict.fromkeys(warnings))", "    pass", 'test_tooling.Tooling.test_ac_test_is_checked_as_evidence'),
    ('lacking test is not reminded', 'scripts/sdd/sync.py', "    collect('Testes da spec ativa', test_pending)", "    pass", 'test_team.Team.test_active_spec_without_test_evidence_is_reminded'),
    ('codex ask stays ask', 'scripts/sdd/codex.py', "    if specific['permissionDecision'] == 'ask':", "    if False:", 'test_harness.Harness.test_codex_adapter_translates_and_refuses'),
    ('mode never blocks', 'scripts/sdd/harness.py', "        if modes.get(key, 'bloqueia') != 'bloqueia':\n            warn.append(text)", "        if True:\n            warn.append(text)", 'test_team.Team.test_same_finding_blocks_once_across_turns'),
    ('default mode blocks everything', 'scripts/sdd/harness.py', "papeis='avisa'", "papeis='bloqueia'", 'test_team.Team.test_modes_decide_what_blocks_and_what_only_warns'),
    ('same finding blocks every turn', 'scripts/sdd/harness.py', "        if repeated or active:", "        if active:", 'test_team.Team.test_same_finding_blocks_once_across_turns'),
    ('unchecked only warns', '.claude/hooks/team.py', "    key = kind + '-erro' if unchecked else kind", "    key = kind", 'test_team.Team.test_modes_decide_what_blocks_and_what_only_warns'),
    ('warning spoken once and lost', 'scripts/sdd/harness.py', "            warn.append(text)\n            continue", "            warn.append(text) if not (STATE / 'stop-seen' / (key + '.w')).exists() else None\n            (STATE / 'stop-seen').mkdir(parents=True, exist_ok=True); (STATE / 'stop-seen' / (key + '.w')).write_text('x')\n            continue", 'test_team.Team.test_modes_decide_what_blocks_and_what_only_warns'),
    ('prompt reminder is silent', '.claude/hooks/team.py', "        lines = [] if caller(payload) else sync.pending()", "        lines = []", 'test_team.Team.test_modes_decide_what_blocks_and_what_only_warns'),
    ('session hides late upper documents', 'scripts/sdd/sdd.py', "            print('- Pendente: ' + line)", "            pass", 'test_team.Team.test_modes_decide_what_blocks_and_what_only_warns'),
    ('codex refuses a warning', 'scripts/sdd/codex.py', "                warnings.append(answer['systemMessage'])\n                continue", "                raise Refused('resposta Stop inválida')", 'test_harness.Harness.test_stop_warning_is_logged_and_passed_on_by_the_codex_adapter'),
    ('value of a global option read as the subcommand', '.claude/hooks/guard.py', "        skip = arg in VALUE_OPTIONS", "        skip = False", 'test_hooks.Hooks.test_ecosystem_writers_need_a_spec_and_readers_pass'),
    ('scoped package split by the lexer', '.claude/hooks/guard.py', "    lexer.wordchars += '@%+:,'", "    pass", 'test_hooks.Hooks.test_ecosystem_writers_need_a_spec_and_readers_pass'),
    ('post-edit timeout leaves children', '.claude/hooks/post_code_edit.py', "            os.killpg(process.pid, signal.SIGKILL)", "            process.kill()", 'test_harness.Harness.test_post_edit_adapter_only_warns'),
    ('distribution check runs on a configured project', 'scripts/tests/test_harness.py', "        if 'bootstrap: pending' not in product.split('---')[1]:\n            return", "        if False:\n            return", 'test_tooling.Tooling.test_suite_stays_green_in_a_configured_project'),
    ('task mode never refuses', 'scripts/sdd/sdd.py', "            if harness.config()['modes']['tasks'] == 'bloqueia':", "            if False:", 'test_team.Team.test_task_mode_warns_or_refuses_the_push'),
    ('ecosystem writer passes without spec', '.claude/hooks/guard.py', "            if reason: return decision('deny', f'{reason} ({writes} escreve arquivos do projeto.)')", "            pass", 'test_hooks.Hooks.test_ecosystem_writers_need_a_spec_and_readers_pass'),
    ('every package command is a writer', '.claude/hooks/guard.py', "    if subs and plain and plain[0] in subs:", "    if subs and plain:", 'test_hooks.Hooks.test_ecosystem_writers_need_a_spec_and_readers_pass'),
    ('post-edit runs on free files', '.claude/hooks/post_code_edit.py', "    if kind != 'code' or not path.is_file():", "    if not path.is_file():", 'test_harness.Harness.test_post_edit_adapter_only_warns'),
    ('post-edit failure is silent', '.claude/hooks/post_code_edit.py', "        if code:\n            found.append", "        if False:\n            found.append", 'test_harness.Harness.test_post_edit_adapter_only_warns'),
    ('happy path only is not pointed out', 'scripts/sdd/sdd.py', "                        if not any(LIMIT.search(", "                        if False and not any(LIMIT.search(", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('test file name counts as what the AC says', 'scripts/sdd/sdd.py', "LIMIT.search(TEST_REF.sub('', block))", "LIMIT.search(block)", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('stray AC is not pointed out', 'scripts/sdd/sdd.py', "                        if strays:\n                            listed", "                        if False:\n                            listed", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('shared test file is a stranger', 'scripts/sdd/sdd.py', "        known = every | owners.get(key, set())", "        known = every", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('depth is asked before the G1 and after the acceptance', 'scripts/sdd/sdd.py', "                if status == 'in_review':\n                    try:", "                if True:\n                    try:", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('design guidance counts as a state', 'scripts/sdd/sdd.py', "    text = '\\n'.join(kept)", "    text = section", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('design without states is silent', 'scripts/sdd/sdd.py', "                    if absent:\n                        warnings.append(f'AVISO [R9]", "                    if False:\n                        warnings.append(f'AVISO [R9]", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('one file spelled two ways is two files', 'scripts/sdd/sdd.py', "    return target.relative_to(root).as_posix() if root in target.parents else None", "    return test_path(raw) if root in target.parents else None", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('only the first line of an AC is read', 'scripts/sdd/sdd.py', "for block in ac_blocks(content)):", "for _, block in acs):", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('a word that contains erro is a limit', 'scripts/sdd/sdd.py', "r'\\berros?\\b|inv[áa]lid", "r'erro|inv[áa]lid", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('any 4xx or 5xx number is a limit', 'scripts/sdd/sdd.py', "r'|\\b(?:responde|devolve|status|c[óo]digo|returns?|code)\\s+[45][0-9]{2}\\b'", "r'|\\b[45][0-9]{2}\\b'", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('an accepted design is still asked', 'scripts/sdd/sdd.py', "status in ('draft', 'in_review'):\n                    absent", "status != 'x':\n                    absent", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('the header of a table counts as a row', 'scripts/sdd/sdd.py', "            if not rule(line) and not header:", "            if not rule(line):", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('a blob of digits is an AC', 'scripts/sdd/sdd.py', "AC[-_]?([0-9]{1,6})([a-z]?)", "AC[-_]?([0-9]+)([a-z]?)", 'test_tooling.Tooling.test_spec_depth_is_pointed_out'),
    ('stop-seen is free to write', '.claude/hooks/guard.py', "'.sdd/infra-check-seen', '.sdd/stop-seen')", "'.sdd/infra-check-seen')", 'test_team.Team.test_same_finding_blocks_once_across_turns'),
]
for name, file, before, after, test in CASES:
    with tempfile.TemporaryDirectory(prefix='sdd-mutation-') as temp:
        target = Path(temp)
        for folder in ('scripts', '.claude', '.specs'):
            shutil.copytree(SOURCE / folder, target / folder, ignore=shutil.ignore_patterns('__pycache__'))
        path = target / file
        content = path.read_text()
        if before not in content:
            raise SystemExit(f'FAIL: mutation anchor missing: {name}')
        path.write_text(content.replace(before, after))
        result = subprocess.run(['python3', '-m', 'unittest', test], cwd=target / 'scripts/tests', env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), text=True, capture_output=True)
        detected = 'FAIL:' in result.stderr or (name == 'Stop emits text' and 'json.decoder.JSONDecodeError' in result.stderr)
        if result.returncode == 0 or not detected:
            raise SystemExit(f'FAIL: counterproof did not fail its assertion: {name}\n{result.stdout}{result.stderr}')
        print(f'OK: regression detects {name}')
