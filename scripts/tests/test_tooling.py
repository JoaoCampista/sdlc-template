import json
import os
from pathlib import Path
import shutil
from support import EVIDENCE, RepoCase, SOURCE, feature


class Tooling(RepoCase):
    def test_index_is_deterministic_and_atomic(self):
        """AC-2: content/mtime stable; duplicate does not replace the good index."""
        path = self.root / '.specs/index.json'
        original, stamp = path.read_bytes(), path.stat().st_mtime_ns
        self.run_script('scripts/sdd/spec-index.sh')
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (original, stamp))
        (self.root / '.specs/duplicate.md').write_text(feature())
        self.assertNotEqual(self.run_script('scripts/sdd/spec-index.sh', ok=False).returncode, 0)
        self.assertEqual(path.read_bytes(), original)

    def test_drift_detects_edit_add_delete_metadata_and_bad_json(self):
        """AC-2: drift compares full artifact metadata and bytes, fails closed."""
        path = self.root / '.specs/features/F-EXAMPLE-V1/spec.md'
        original = path.read_text()
        path.write_text(original + '\nchanged\n')
        self.assertNotEqual(self.run_script('scripts/sdd/spec-drift.sh', ok=False).returncode, 0)
        path.write_text(original)
        other = self.root / '.specs/extra.md'
        other.write_text(feature('F-OTHER-V1'))
        self.assertNotEqual(self.run_script('scripts/sdd/spec-drift.sh', ok=False).returncode, 0)
        other.unlink()
        path.unlink()
        self.assertNotEqual(self.run_script('scripts/sdd/spec-drift.sh', ok=False).returncode, 0)
        path.write_text(original)
        index = self.root / '.specs/index.json'
        content = json.loads(index.read_text()); content['artifacts'][0]['status'] = 'deprecated'
        index.write_text(json.dumps(content))
        self.assertNotEqual(self.run_script('scripts/sdd/spec-drift.sh', ok=False).returncode, 0)
        index.write_text('{broken')
        self.assertNotEqual(self.run_script('scripts/sdd/spec-drift.sh', ok=False).returncode, 0)

    def test_setup_is_idempotent_preserves_identity_state_and_no_commit(self):
        """AC-1: no hidden commit or state reset."""
        self.activate()
        for _ in range(2): self.run_script('scripts/setup.sh')
        self.assertEqual((self.root / '.sdd/active-spec').read_text().strip(), 'F-EXAMPLE-V1')
        self.assertEqual(self.git('config', 'user.email').stdout.strip(), 'fixture@example.invalid')
        self.assertNotEqual(self.git('rev-parse', '--verify', 'HEAD', ok=False).returncode, 0)
        self.run_script('scripts/doctor.sh')

    def test_setup_preserves_foreign_hooks_and_custom_hookspath(self):
        """AC-1: foreign hooks remain byte identical."""
        hook = self.root / '.git/hooks/pre-commit'
        hook.write_text('#!/bin/sh\necho foreign\n')
        self.assertNotEqual(self.run_script('scripts/setup.sh', ok=False).returncode, 0)
        self.assertEqual(hook.read_text(), '#!/bin/sh\necho foreign\n')
        self.assertFalse((self.root / '.git/hooks/commit-msg').exists())
        hook.unlink()
        self.git('config', 'core.hooksPath', '.custom-hooks')
        self.assertNotEqual(self.run_script('scripts/setup.sh', ok=False).returncode, 0)
        self.assertEqual(self.git('config', 'core.hooksPath').stdout.strip(), '.custom-hooks')

    def test_setup_supports_worktree(self):
        """AC-1: .git file, isolated active-spec and correct hook location."""
        self.baseline()
        target = self.root.parent / 'other worktree'
        self.git('worktree', 'add', '-qb', 'fixture-other', str(target))
        env = dict(self.env, CLAUDE_PROJECT_DIR=str(target))
        self.run_cmd(['bash', 'scripts/setup.sh'], cwd=target, env=env)
        self.assertTrue((target / '.git').is_file())
        self.run_cmd(['bash', 'scripts/doctor.sh'], cwd=target, env=env)

    def test_lint_design_tasks_status_and_approval(self):
        """AC-7: design is canonical, malformed tasks/status and approval rejected."""
        template = (SOURCE / '.specs/features/_TEMPLATE/design.md').read_text()
        template = template.replace('<DOMINIO>', 'EXAMPLE').replace('<YYYY-MM-DD>', '2026-10-26')
        import re
        template = re.sub(r'<[^>]+>', 'example', template)
        design = self.root / '.specs/features/F-EXAMPLE-V1/design.md'
        design.write_text(template)
        self.run_script('scripts/sdd/spec-lint.sh', str(design))
        self.run_script('scripts/sdd/spec-index.sh')
        self.assertIn('DESIGN-F-EXAMPLE-V1', json.loads((self.root / '.specs/index.json').read_text())['hashes'])
        self.activate('unexpected')
        self.assertNotEqual(self.run_script('scripts/sdd/spec-lint-all.sh', ok=False).returncode, 0)
        self.activate('approved')
        (self.root / 'tests/example.py').unlink()
        self.assertNotEqual(self.run_script('scripts/sdd/spec-lint-all.sh', ok=False).returncode, 0)
        self.activate()
        task = self.root / '.specs/tasks.md'
        task.write_text('---\nid: TASKS-F-EXAMPLE-V1\nkind: tasks\ntitle: Tasks\nparent: F-EXAMPLE-V1\nversion: 0.1.0\nstatus: draft\nlast_updated: 2026-10-26\n---\n| T-001 | missing AC | todo |\n')
        self.assertNotEqual(self.run_script('scripts/sdd/spec-lint-all.sh', ok=False).returncode, 0)

    def test_commit_validates_staged_content_not_worktree(self):
        """AC-6: disk fixed/stage broken fails, disk broken/stage valid succeeds."""
        self.baseline(); self.install(); self.activate()
        spec = self.root / '.specs/features/F-EXAMPLE-V1/spec.md'
        original = spec.read_text()
        spec.write_text(original + '\nunstaged initially\n')
        self.git('add', '.specs/features/F-EXAMPLE-V1/spec.md')
        spec.write_text(original)
        self.assertNotEqual(self.git('commit', '-qm', 'feat: invalid stage', ok=False).returncode, 0)
        self.git('add', '.specs/features/F-EXAMPLE-V1/spec.md')
        (self.root / 'tests/example.py').write_text('pass\n# staged change\n')
        self.git('add', 'tests/example.py')
        spec.write_text(original + '\nnot in stage\n')
        self.git('commit', '-qm', 'feat: valid stage')
        import hashlib
        self.assertIn(hashlib.sha256(original.encode()).hexdigest(), self.git('log', '-1', '--format=%B').stdout)
        self.assertEqual(self.git('log', '-1', '--format=%s').stdout.strip(), 'feat: valid stage')

    def test_amend_refreshes_hash_preserves_refs(self):
        """AC-6: no stale hash on amend; task refs survive."""
        self.baseline(); self.install(); self.activate()
        spec = self.root / '.specs/features/F-EXAMPLE-V1/spec.md'
        spec.write_text(spec.read_text() + '\nrevision\n')
        self.run_script('scripts/sdd/spec-index.sh'); self.git('add', '.specs')
        self.git('commit', '--amend', '-qm', 'feat: revised\n\nRefs: F-EXAMPLE-V1 AC-1 T-001\nSpec-Hash: sha256:old')
        message = self.git('log', '-1', '--format=%B').stdout
        self.assertEqual(message.count('Spec-Hash:'), 1)
        self.assertNotIn('sha256:old', message)
        self.assertIn('AC-1 T-001', message)
        self.assertEqual(self.git('log', '-1', '--format=%s').stdout.strip(), 'feat: revised')
        trailers = self.git('interpret-trailers', '--parse', data=message).stdout
        self.assertIn('Refs: F-EXAMPLE-V1 AC-1 T-001', trailers)
        self.assertIn('Spec-Hash:', trailers)

    def test_staged_validator_and_missing_spec_fail(self):
        """AC-6: use the staged validator, and fail if active spec absent from stage."""
        self.baseline(); self.install()
        script = self.root / 'scripts/sdd/spec-lint-all.sh'
        old = script.read_text()
        script.write_text('#!/bin/sh\nexit 1\n')
        self.git('add', 'scripts/sdd/spec-lint-all.sh'); script.write_text(old)
        self.assertNotEqual(self.git('commit', '-qm', 'test: staged validator', ok=False).returncode, 0)
        self.git('add', 'scripts/sdd/spec-lint-all.sh')
        self.activate()
        self.git('rm', '.specs/features/F-EXAMPLE-V1/spec.md')
        self.run_script('scripts/sdd/spec-index.sh'); self.git('add', '.specs/index.json')
        self.assertNotEqual(self.git('commit', '-qm', 'test: removed active spec', ok=False).returncode, 0)

    def test_prepush_checks_sent_revision_not_disk(self):
        """AC-6: clean disk cannot hide drift in pushed commit."""
        self.baseline()
        good = self.git('rev-parse', 'HEAD').stdout.strip()
        spec = self.root / '.specs/features/F-EXAMPLE-V1/spec.md'
        spec.write_text(spec.read_text() + '\nbad committed spec\n')
        self.git('add', '.specs/features/F-EXAMPLE-V1/spec.md')
        self.git('commit', '-qm', 'test: invalid revision') # fixture before hooks installed
        bad = self.git('rev-parse', 'HEAD').stdout.strip()
        self.run_script('scripts/sdd/spec-index.sh')
        zeros = '0' * 40
        self.assertNotEqual(self.run_script('scripts/sdd/git-pre-push.sh', data=f'refs/heads/main {bad} refs/heads/main {zeros}\n', ok=False).returncode, 0)
        self.run_script('scripts/sdd/git-pre-push.sh', data=f'refs/heads/main {good} refs/heads/main {zeros}\n')
        self.run_script('scripts/sdd/git-pre-push.sh', data=f'(delete) {zeros} refs/heads/old {good}\n')

    def test_git_hook_ignores_foreign_session_root(self):
        """AC-6 regression: Git target, not parent assistant env, owns the stage."""
        self.baseline(); self.install()
        foreign = self.root.parent / 'foreign'
        import shutil
        shutil.copytree(self.root, foreign, ignore=shutil.ignore_patterns('.git', '.sdd'))
        env = dict(self.env, CLAUDE_PROJECT_DIR=str(foreign))
        self.run_cmd(['git', 'init', '-q'], cwd=foreign, env=env)
        self.run_cmd(['git', 'add', '.specs', 'scripts', '.claude', 'tests', '.gitignore'], cwd=foreign, env=env)
        spec = self.root / '.specs/features/F-EXAMPLE-V1/spec.md'
        spec.write_text(spec.read_text() + '\ninvalid stage\n')
        self.git('add', '.specs/features/F-EXAMPLE-V1/spec.md')
        self.assertNotEqual(self.git('commit', '-qm', 'feat: cross repo', env=env, ok=False).returncode, 0)
        self.run_script('scripts/sdd/spec-index.sh'); self.git('add', '.specs')
        (foreign / '.sdd').mkdir(); (foreign / '.sdd/active-spec').write_text('F-EXAMPLE-V1')
        self.git('commit', '-qm', 'feat: own repo', env=env)
        self.assertNotIn('Spec-Hash:', self.git('log', '-1', '--format=%B').stdout)

    def test_partial_placeholders_and_invalid_index_status(self):
        """AC-2/7: retain template lint coverage and preserve index on invalid metadata."""
        spec = self.root / '.specs/features/F-EXAMPLE-V1/spec.md'
        for placeholder in ('<contrato técnico interno: interface, invariantes>', 'Como <papel>, quero <ação>, para <valor>.'):
            spec.write_text(feature() + '\n' + placeholder)
            self.assertNotEqual(self.run_script('scripts/sdd/spec-lint-all.sh', ok=False).returncode, 0)
        original = (self.root / '.specs/index.json').read_bytes()
        spec.write_text(feature(status='bogus'))
        self.assertNotEqual(self.run_script('scripts/sdd/spec-index.sh', ok=False).returncode, 0)
        self.assertEqual(original, (self.root / '.specs/index.json').read_bytes())

    def test_one_page_spec_template_and_configured_project(self):
        """AC-21: the one-page model passes the lint; setup before the first commit says how to start the marks."""
        import re
        template = (SOURCE / '.specs/features/_TEMPLATE/spec-1pagina.md').read_text()
        self.assertLessEqual(len(template.splitlines()), 60)
        filled = re.sub(r'<[^>]+>', 'example', template.replace('F-<DOMINIO>-V1', 'F-ONEPAGE-V1').replace('<YYYY-MM-DD>', '2026-12-04'))
        target = self.root / '.specs/features/F-ONEPAGE-V1/spec.md'
        target.parent.mkdir()
        target.write_text(filled.replace('status: draft', 'status: in_review'))
        self.run_script('scripts/sdd/spec-lint.sh', str(target))
        target.write_text(filled.replace('@test:example', ''))
        self.assertIn('sem @test', self.run_script('scripts/sdd/spec-lint.sh', str(target), ok=False).stderr)
        target.write_text(filled)
        self.run_script('scripts/sdd/spec-index.sh')
        setup = self.run_cmd(['bash', 'scripts/setup.sh'])
        self.assertIn('depois do primeiro commit', setup.stdout)
        self.assertFalse((self.root / '.sdd/governance-head').exists())
        self.assertNotIn('INFRA ILEGÍVEL', self.hook('session-start.sh', {}).stdout)
        self.baseline()
        self.assertNotIn('depois do primeiro commit', self.run_cmd(['bash', 'scripts/setup.sh']).stdout)
        self.assertTrue((self.root / '.sdd/governance-head').exists())

    def test_suite_stays_green_in_a_configured_project(self):
        """AC-21: after the bootstrap and with the project's own configuration, the distribution checks step aside."""
        copy = self.root.parent / 'adopted'
        for folder in ('scripts', '.claude', '.specs'):
            shutil.copytree(SOURCE / folder, copy / folder, ignore=shutil.ignore_patterns('__pycache__'))
        product = copy / '.specs/product/product-spec.md'
        product.write_text(product.read_text().replace('bootstrap: pending', 'bootstrap: complete').replace('Produto a definir', 'Loja'))
        (copy / '.claude/deploy-stage.json').write_text('{"stage": "desenvolvimento"}')
        (copy / '.claude/harness.json').write_text(json.dumps(dict(
            roles=dict(design=dict(paths=['apps/web/src']), arquiteto=dict(paths=['apps/api'])), infra_roots=[dict(name='cloud', dir='infra')],
            fences=[dict(name='tipos', run=['npx', 'tsc', '-p', 'apps/web'], paths=['apps/web'])], modes=dict(papeis='bloqueia'),
            writers=[['make', 'scaffold']], post_edit=[dict(name='formato', match=['*.ts'], run=['npx', 'prettier', '--write', '{file}'])])))
        env = {key: value for key, value in self.env.items() if key != 'CLAUDE_PROJECT_DIR'}
        for name in ('test_harness.Harness.test_distributed_configuration_is_inert_and_valid', 'test_hooks.Hooks.test_bootstrap_and_templates_are_product_independent'):
            result = self.run_cmd(['python3', '-m', 'unittest', name], cwd=copy / 'scripts/tests', env=env, ok=False)
            self.assertEqual(result.returncode, 0, result.stderr)
        # The same two tests still protect the distributed template: a product path shipped by mistake fails them.
        pristine = self.root.parent / 'pristine'
        for folder in ('scripts', '.claude', '.specs'):
            shutil.copytree(SOURCE / folder, pristine / folder, ignore=shutil.ignore_patterns('__pycache__'))
        # The copy is put back in the distributed state: this suite also runs inside a project that finished its bootstrap.
        product = pristine / '.specs/product/product-spec.md'
        product.write_text(product.read_text().replace('bootstrap: complete', 'bootstrap: pending'))
        (pristine / '.claude/deploy-stage.json').unlink(missing_ok=True)
        (pristine / '.claude/harness.json').write_text(json.dumps(dict(roles=dict(design=dict(paths=['apps/web/src'])), infra_roots=[], fences=[])))
        result = self.run_cmd(['python3', '-m', 'unittest', 'test_harness.Harness.test_distributed_configuration_is_inert_and_valid'], cwd=pristine / 'scripts/tests', env=env, ok=False)
        self.assertNotEqual(result.returncode, 0)

    def test_ac_test_is_checked_as_evidence(self):
        """AC-22: the test of an AC must exist, name the AC and assert; refused at approved, pointed out in review."""
        spec = self.root / '.specs/features/F-EXAMPLE-V1/spec.md'
        test = self.root / 'tests/example.py'
        lint = lambda ok=True: self.run_script('scripts/sdd/spec-lint.sh', str(spec), ok=ok)
        good = test.read_text()
        cases = [  # (content of the test file or None for a missing file, what the lint must say)
            (None, 'R5 @test não existe'),
            ('', 'R6 AC-1: o teste não cita AC-1'),
            ('', 'R7 AC-1: teste sem asserção'),
            ('# AC-1\npass\n', 'R7 AC-1: teste sem asserção'),
            ('def test():\n    assert True\n', 'R6 AC-1: o teste não cita AC-1'),
            ('def test():  # AC-10 and AC-' + '1b\n    assert True\n', 'R6 AC-1: o teste não cita AC-1'),  # another AC is not this one (split so this file names no AC the spec lacks)
            ('def test():  # TAC-1, XAC_1\n    assert True\n', 'R6 AC-1: o teste não cita AC-1'),  # nor a longer word that ends like it
            ('# AC-1\n# TODO: assert the total later\n// expect(total) soon\n', 'R7 AC-1: teste sem asserção'),  # a reminder in a comment is not a test
            ('AC-1: this file should verify the total someday.\n', 'R7 AC-1: teste sem asserção'),  # nor is prose
            ('x' * 2_100_000 + good, 'R6 AC-1: o teste não cita AC-1'),  # read up to a limit, never whole: what lies beyond is not evidence
        ]
        for content, message in cases:
            test.unlink(missing_ok=True)
            if content is not None: test.write_text(content)
            spec.write_text(feature(status='approved'))
            result = lint(ok=False)
            self.assertNotEqual(result.returncode, 0, message)
            self.assertIn(message, result.stderr)
            # In review the same lack never fails the edit: the test is written after the G1. It is pointed out.
            spec.write_text(feature(status='in_review'))
            result = lint()
            self.assertIn('AVISO [R5]', result.stdout, message)
            self.assertIn('AC-1 (', result.stdout)
            spec.write_text(feature(status='draft'))
            self.assertNotIn('AVISO', lint().stdout)
        # Evidence in the forms of other test libraries passes; the check is of form and says so nowhere as proof.
        forms = (good, "it('AC-1 soma', () => { expect(1 + 1).toBe(2); });\n", 'func TestSoma(t *testing.T) { // AC-1\n  if 1+1 != 2 { t.Fatal("x") }\n}\n', '// AC-1\nXCTAssertEqual(1 + 1, 2)\n',
                 'def test_AC_1_soma():\n    assert 1 + 1 == 2\n', 'def test_ac_1():\n    with pytest.raises(ValueError):\n        soma()\n',  # a function name cannot carry the hyphen
                 '# AC-1\nrequire.NoError(t, err)\n', '@test "AC-1 soma" {\n  [ "$status" -eq 0 ]\n}\n', '# AC-1\n  refute soma()\n', '// AC-1\n  #expect(soma() == 2)\n')
        for content in forms:
            test.write_text(content)
            spec.write_text(feature(status='approved'))
            self.assertNotIn('AVISO', lint().stdout)
        # A case suffix is not the path; the project names its own assertion; a broken configuration opens no door.
        test.write_text('# AC-1\ncheck_that(total, 2)\n')
        spec.write_text(feature(status='approved').replace('@test:tests/example.py', '@test:tests/example.py::test_works'))
        self.assertIn('R7 AC-1: teste sem asserção: tests/example.py', lint(ok=False).stderr)
        self.harness_config(assertions=[r'\bcheck_that\('])
        lint()
        (self.root / '.claude/harness.json').write_text(json.dumps(dict(assertions=['('])))
        self.assertIn('R7 AC-1', lint(ok=False).stderr)
        self.harness_config()
        test.write_text(good)
        # At the edit the agent is told once, not once per script that lints.
        spec.write_text(feature(status='in_review'))
        test.unlink()
        told = self.hook('post-spec-edit.sh', dict(cwd=str(self.root), tool_input=dict(file_path=str(spec)))).stdout
        self.assertEqual(told.count('AVISO [R5]'), 1)
        self.assertIn('AC-1 (R5 @test não existe: tests/example.py)', told)
        for word in ('prova', 'provad', 'cobert'):  # form only: nothing claims the test proves the AC
            self.assertNotIn(word, told.lower())
        test.write_text(good)
        # Two ACs on one file: each must be named.
        spec.write_text(feature(status='approved').replace('- **AC-1.** Works. @test:tests/example.py', '- **AC-1.** Works. @test:tests/example.py\n- **AC-2.** Fails well. @test:tests/example.py'))
        self.assertIn('R6 AC-2: o teste não cita AC-2', lint(ok=False).stderr)
        test.write_text(good + '# AC-2\n')
        lint()
        # The commit refuses an approved spec whose test lost its evidence (the staged snapshot is what is read).
        self.baseline()
        self.install()
        test.write_text('pass\n')
        self.git('add', 'tests/example.py')
        refused = self.git('commit', '-qm', 'test: empty', ok=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn('R6 AC-1', refused.stdout + refused.stderr)
        # The push refuses it too: what is read is the revision being sent, not the disk.
        self.git('reset', '-q')
        self.git('commit', '-qnm', 'test: empty', 'tests/example.py')
        test.write_text(good)  # the disk is fine again; the commit is not
        head, zeros = self.git('rev-parse', 'HEAD').stdout.strip(), '0' * 40
        pushed = self.run_script('scripts/sdd/git-pre-push.sh', data=f'refs/heads/main {head} refs/heads/main {zeros}\n', ok=False)
        self.assertNotEqual(pushed.returncode, 0)
        self.assertIn('R6 AC-1', pushed.stdout + pushed.stderr)

    def test_spec_depth_is_pointed_out(self):
        """AC-23: in review the lint points out a spec with only the happy path, a test that names an AC no spec has
        and a design that skips a state; it is a warning, never a refusal, and says nothing in draft or approved."""
        spec = self.root / '.specs/features/F-EXAMPLE-V1/spec.md'
        test = self.root / 'tests/example.py'
        lint = lambda path=spec: self.run_script('scripts/sdd/spec-lint.sh', str(path)).stdout
        one = '- **AC-1.** Works. @test:tests/example.py'
        both = feature().replace(one, one + '\n- **AC-2.** A wrong word is refused and nothing is saved. @test:tests/example.py')
        # Only the happy path (R10).
        self.assertIn('AVISO [R10]', lint())
        (self.root / 'tests/error.py').write_text(EVIDENCE)
        spec.write_text(feature().replace('tests/example.py', 'tests/error.py'))
        self.assertIn('AVISO [R10]', lint())  # the name of the test file is not what the AC says
        for status in ('draft', 'approved'):  # before the G1 nothing is asked; after the acceptance it is late
            spec.write_text(feature(status=status))
            self.assertNotIn('AVISO', lint())
        spec.write_text(both)
        test.write_text(EVIDENCE + '# AC-2\n')
        self.assertNotIn('AVISO', lint())
        # A test that names an AC no spec pointing at it has (R8).
        test.write_text(EVIDENCE + '# AC-2\n# AC-7: the list starts empty\ndef test_ac_' + '12b(): assert True\n')  # split, like above
        told = lint()
        self.assertIn('AVISO [R8]', told)
        self.assertIn('tests/example.py (AC-7, AC-' + '12b)', told)
        for status in ('draft', 'approved'):
            spec.write_text(both.replace('status: in_review', f'status: {status}'))
            self.assertNotIn('AVISO', lint())
        spec.write_text(both)
        other = self.root / '.specs/features/F-OTHER-V1'
        other.mkdir()
        (other / 'spec.md').write_text(feature('F-OTHER-V1').replace('- **AC-1.** Works.', '- **AC-7.** Fails well when the list is empty. @test:tests/example.py\n- **AC-' + '12b.** Refuses the rest.'))
        self.assertNotIn('AVISO', lint())  # a file two specs point at is a stranger to neither
        self.assertNotIn('AVISO', lint(other / 'spec.md'))
        (other / 'spec.md').write_text((other / 'spec.md').read_text().replace('@test:tests/example.py', '@test:./tests//example.py'))
        self.assertNotIn('AVISO', lint())  # the same file however each spec spells the path
        self.assertNotIn('AVISO', lint(other / 'spec.md'))
        shutil.rmtree(other)
        # What the check cannot read is never a refusal: a number no AC has does not break the lint.
        test.write_text(EVIDENCE + '# AC-2\nBLOB = "AC' + '7' * 5000 + '"\n')
        self.assertNotIn('AVISO', lint())
        # The whole AC is read, with its sub-items; a word that only contains "erro" or a plain quantity is no limit.
        test.write_text(EVIDENCE)
        for body, warned in (('Cadastro de cliente.', True), ('Cadastro de cliente. @test:tests/example.py\n  - e-mail incorreto volta ao formulário', False), ('O envio acima de 10 MB é bloqueado.', False),
                             ('Blocks the push when the tasks are stale.', False), ('A ferrovia aparece no mapa com 500 pontos.', True), ('Dismissing the banner keeps the draft.', True), ('Responde 404 fora da lista.', False)):
            spec.write_text(feature().replace(one, f'- **AC-1.** {body}' + ('' if '@test' in body else ' @test:tests/example.py')))
            self.assertEqual('AVISO [R10]' in lint(), warned, body)
        # At the edit of the spec the agent hears the stray AC once.
        spec.write_text(both)
        test.write_text(EVIDENCE + '# AC-2\n# AC-9\n')
        heard = self.hook('post-spec-edit.sh', dict(cwd=str(self.root), tool_input=dict(file_path=str(spec)))).stdout
        self.assertEqual(heard.count('AVISO [R8]'), 1)
        test.write_text(EVIDENCE + '# AC-2\n')
        # At the edit the agent hears it, as with the other warnings.
        spec.write_text(feature())
        test.write_text(EVIDENCE)
        heard = self.hook('post-spec-edit.sh', dict(cwd=str(self.root), tool_input=dict(file_path=str(spec)))).stdout
        self.assertEqual(heard.count('AVISO [R10]'), 1)
        # A design that skips a state (R9): the guidance paragraph of the template names them all and does not count.
        import re
        template = (SOURCE / '.specs/features/_TEMPLATE/design.md').read_text().replace('<DOMINIO>', 'EXAMPLE').replace('<YYYY-MM-DD>', '2026-10-26')
        template = re.sub(r'<[^>]+>', 'example', template)
        row = '| example | example | example | example | example | example |'
        self.assertIn(row, template)
        self.assertRegex(template.split('## Estado por estado', 1)[1].split('\n## ', 1)[0], 'carregamento.*vazio.*erro')
        design = self.root / '.specs/features/F-EXAMPLE-V1/design.md'
        design.write_text(template)
        self.assertIn('AVISO [R9]', lint(design))
        self.assertIn('sem linha para: carregamento, vazio, erro', lint(design))
        design.write_text(template.replace(row, '| Carregando | web | ref | Aviso | Aguarde | foco |\n| Erro do servidor | web | ref | Aviso | Tente de novo | foco |'))
        self.assertIn('sem linha para: vazio;', lint(design))
        design.write_text(template.replace(row, '| Carregando | web | ref | Aviso | Aguarde | foco |\n| Erro do servidor | web | ref | Aviso | Tente de novo | foco |\n\n- Vazio: não se aplica, a tela sempre tem o formulário.'))
        self.assertNotIn('AVISO', lint(design))
        design.write_text(template.replace('applicable: true', 'applicable: false'))
        self.assertNotIn('AVISO', lint(design))
        # While the design can change: draft and in review speak; after its acceptance, or retired, it is silent.
        for status, warned in (('draft', True), ('in_review', True), ('approved', False), ('deprecated', False)):
            design.write_text(template.replace('status: draft', f'status: {status}'))
            self.assertEqual('AVISO [R9]' in lint(design), warned, status)
        # The header of a table is not a row, in any table of the section; numbered items and sub-headings are answers.
        design.write_text(template.replace(row, row + '\n\n| Variante | Carregamento | Vazio | Erro |\n|---|---|---|---|\n| mobile | igual | igual | igual |'))
        self.assertIn('sem linha para: carregamento, vazio, erro', lint(design))
        design.write_text(template.replace(row, row + '\n\n1. Carregando: esqueleto da lista.\n2. Vazio: não se aplica.\n\n### Erro do servidor\nAviso com nova tentativa.'))
        self.assertNotIn('AVISO', lint(design))
        # At the edit of the design the agent hears it once.
        design.write_text(template)
        heard = self.hook('post-spec-edit.sh', dict(cwd=str(self.root), tool_input=dict(file_path=str(design)))).stdout
        self.assertEqual(heard.count('AVISO [R9]'), 1)

