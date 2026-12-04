---
id: TASKS-F-SDD-TOOLING-V1
kind: tasks
title: Tarefas de evolução do tooling
parent: F-SDD-TOOLING-V1
version: 0.5.1
status: in_review
last_updated: 2026-12-04
---

| ID | Descrição | AC | Status | Evidência |
|---|---|---|---|---|
| T-001 | Setup e Git verificam o conteúdo efetivo | AC-1, AC-6 | done | scripts/tests/test_tooling.py |
| T-002 | Índice e lint determinísticos | AC-2, AC-7 | done | scripts/tests/test_tooling.py |
| T-003 | Guards e ciclo de sessão com contrato testado | AC-3, AC-4, AC-5 | done | scripts/tests/test_hooks.py |
| T-004 | Templates e relato de aprendizados sem dados de produto | AC-7, AC-8 | done | docs/learned-practices.md |
| T-005 | Runner com registro de cada rodada, relatório e hooks Git pelo runner | AC-9, AC-15 | done | scripts/tests/test_harness.py, test_team.py (hooks Git pelo runner) |
| T-006 | Estágio, rodada longa, veredito do check e verificação da junção | AC-10, AC-11 | done | scripts/tests/test_harness.py |
| T-007 | Travas do Stop: governança, papéis e IaC; aviso de clarificação na edição | AC-12, AC-13 | done | scripts/tests/test_team.py |
| T-008 | Subagentes: enforcement, mensagens e revisor; agentes dos papéis | AC-14 | done | scripts/tests/test_team.py; .claude/agents/ |
| T-009 | Tasks acompanham o push | AC-15 | done | scripts/tests/test_team.py |
| T-010 | Adaptador do Codex e instalador | AC-16 | done | scripts/tests/test_harness.py; disparo no Codex real não exercitado |
| T-011 | Lei, contexto, guias do time e do time paralelo, relato da segunda leitura | AC-8 | done | AGENTS.md, CLAUDE.md, docs/team.md, docs/parallel-team.md, docs/hooks.md, docs/learned-practices.md |
| T-012 | Modos das cobranças (fim do turno e tasks no push) e achado repetido | AC-17, AC-18 | done | scripts/tests/test_team.py (modos, lembrete a cada pedido e sessão, push, achado repetido), test_harness.py (registro e Codex); contraprovas em mutation_checks.py |
| T-013 | Escritores do ecossistema no guard Bash; Monitor no mesmo guard | AC-19 | done | scripts/tests/test_hooks.py (formas de monorepo, pacote com escopo, fora do repositório, Monitor com comando e com socket); contraprovas; o disparo do Monitor no cliente real não foi exercitado |
| T-014 | Adaptador pós-edição | AC-20 | done | scripts/tests/test_harness.py (fim da saída, segredo, teto com filhos); contraprovas |
| T-015 | Adoção: suíte de projeto configurado, marcas, papéis na sessão, spec de uma página, guias | AC-21 | done | scripts/tests/test_tooling.py (inclusive os testes de distribuição contra uma cópia configurada), test_team.py; docs/hooks.md |
| T-016 | O teste de cada AC conferido como evidência: existe, cita a AC, tem asserção | AC-22 | done | scripts/tests/test_tooling.py (lint, edição, commit e push), test_team.py (lembrete a cada pedido, sessão e fim do turno); contraprovas em mutation_checks.py |
| T-017 | Profundidade da spec: critério de pronta para o G1, relato das decisões sem a spec, avisos R8, R9 e R10 | AC-23 | done | scripts/tests/test_tooling.py (os três avisos, cada um calado fora dos seus estados, arquivo de duas specs com caminhos diferentes, AC com subitens, número que o lint não lê, edição da spec e do design); contraprovas em mutation_checks.py; AGENTS.md, CLAUDE.md, .claude/rules/specs.md, modelos, docs/hooks.md |

Validação do integrador em 2026-10-26: make check (24 testes), make test-mutations (4 contraprovas), make doctor e revisão adversarial independente após correções. Smoke automático do Claude e CI remota são limites registrados no postmortem.

Validação do integrador em 2026-11-12 (v0.2.0): make check e make test-mutations executados nesta data, com o resultado no postmortem PM-harness-absorption-2026-11-12. O disparo dos hooks novos no cliente real e o adaptador do Codex no runtime dele são limites registrados lá.

Revisão adversarial de 2026-11-12 sobre c1a9579 (BLOQUEAR: um alto, cinco médios) reabriu T-006, T-007, T-008 e T-009; as correções entraram em 66d4bf1 com teste e contraprova, e as quatro voltaram a done. Detalhe no postmortem.

Validação do integrador em 2026-12-04 (v0.3.0): make check e make test-mutations executados nesta data. Revisão adversarial somente leitura em três lentes sobre 76b7a39 (três altos, oito médios, o resto baixo; todos reproduzidos): o aviso que sumia depois da primeira vez, o adaptador do Codex que recusava o aviso, o gerenciador de pacotes com opção global ou pacote com escopo, o Monitor com socket, a suíte vermelha depois do bootstrap e a saída do lint cortada. As correções entraram no commit seguinte, com teste e contraprova. Limites: o disparo real do UserPromptSubmit, do systemMessage do Stop e do Monitor no cliente não foi exercitado aqui (só os scripts, com a entrada do protocolo); o texto do drift é constante, então um segundo drift diferente não bloqueia de novo enquanto o primeiro persiste (o commit e o push o recusam).

Validação do integrador em 2026-12-04 (v0.4.0): make check e make test-mutations executados nesta data. Revisão adversarial somente leitura em duas lentes sobre 029bf34 (nenhum alto, sete médios, o resto baixo; todos reproduzidos): nome de função sem hífen recusado na citação da AC, bibliotecas de teste reais não reconhecidas, lembrete em comentário aceito como asserção, spec ativa ilegível que só avisava, arquivo grande estourando o tempo do lembrete, aviso duplicado na edição e falta de nota para quem atualiza. As correções entraram no commit seguinte, com teste e contraprova. Limites: a emenda da Constitution (1.2.0) aguarda a aprovação explícita da §9 na revisão do PR; teste versionado como symlink ou em submódulo é lido como ausente no commit; o disparo no cliente real não foi exercitado.

Validação do integrador em 2026-12-04 (v0.5.0 e v0.5.1): make check e make test-mutations executados nesta data. A v0.5.0 foi publicada antes de a revisão adversarial terminar, a pedido do mantenedor. A revisão somente leitura em duas lentes sobre b80e5f1 (nenhum alto, três médios e o resto baixo, reproduzidos) gerou a v0.5.1: custo quadrático do lint, R9 falando em design aceito e o modelo que mandava escrever AC sem teste. Ficaram como limite declarado: o R10 por palavras e o R9 pelo nome do estado. A v0.5.1 não teve revisão independente.
