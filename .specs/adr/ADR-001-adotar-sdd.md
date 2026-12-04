---
id: ADR-001
kind: adr
title: Adotar desenvolvimento dirigido por especificação (SDD) com enforcement por hooks
parent: PROD-001
version: 1.3.0
status: accepted
date: 2026-09-05
deciders: [ceia]
related: [CONST-001]
supersedes: []
amends: []
last_updated: 2026-12-04
---

# ADR-001 — Adotar SDD com enforcement por hooks

## Contexto
Agentes de código tornam o código barato e o julgamento caro. Sem contrato explícito, a intenção se perde
(dívida de intenção), o entendimento se perde (dívida cognitiva) e a velocidade vira dívida técnica.
Método herdado do `ai-4sdlc-platform` (CEIA/UFG).

## Decisão
`.specs/` é a fonte da verdade. Toda mudança não-trivial nasce em spec; decisões arquiteturais nascem em ADR;
fechamentos e incidentes geram postmortem. O enforcement é determinístico: hook do Claude Code bloqueia edição de
código sem spec ativa; git hooks validam Conventional Commits e anexam `Spec-Hash`; `spec-drift` roda em
pre-commit/pre-push/CI.

## Consequências
- Positivas: rastreabilidade, revisão focada em ACs, onboarding pelo repositório, base para auditoria.
- Negativas: atrito inicial; specs podem inflar (mitigação: lint R1–R5, Regra 7 contra ADR-ticket).

## Alternativas consideradas
- Só CLAUDE.md com "por favor escreva specs" — rejeitada: contexto não é enforcement.
- Spec-as-source (código 100% gerado da spec) — rejeitada por ora: exige tooling que não temos.

## Riscos
- Time contornar com `--no-verify` — mitigação: auditoria em postmortem (Regra 9).

## Fences contra regressão
`scripts/sdd/spec-drift.sh` no CI; hook `PreToolUse` em `.claude/settings.json`.

## Revisões
- 2026-10-26: evolução solicitada pelo mantenedor. Python 3.9+ (biblioteca padrão) passa a ser dependência do tooling, não da stack do produto. Hash e validação usam o snapshot do Git; índice determinístico; guards testados e conservadores. Alternativas: transplantar o guard específico (rejeitado: acoplamento ao produto); manter parsing complexo só em shell (rejeitado: custo de caminhos/JSON). Custo aceito: instalar Python além de Git/jq. Limites e contratos em docs/hooks.md; regressões em scripts/tests/.
- 2026-11-12: segunda leitura do uso real, pedida pelo mantenedor. O enforcement passa a registrar cada rodada de hook; o Stop também bloqueia documento de cima atrasado, caminho de papel mudado sem o subagente e IaC sem apply; o estágio declarado decide o que pergunta ao humano; subagentes de papel (produto, design, arquiteto, juridico) e adaptador opcional do Codex. Alternativas: copiar os scripts de origem (rejeitado: acoplados à stack e ao ambiente dela); deixar os controles só como texto (rejeitado: contexto não é enforcement). Custo aceito: mais hooks por evento e um arquivo de configuração do projeto (.claude/harness.json), vazio até o esqueleto. Contratos na F-SDD-TOOLING-V1 v0.2.0 (AC-9 a AC-16).
- 2026-12-04: terceira leitura do uso real, pedida pelo mantenedor. As cobranças do fim do turno e a das tasks no push passam a ter modo (bloqueia ou avisa) em .claude/harness.json; por padrão só o drift bloqueia e o resto avisa em toda parada, a cada pedido e a cada sessão. Alternativas: manter todas bloqueando (rejeitado: o projeto de origem mediu o mesmo achado bloqueando de 4 a 7 vezes em menos de meia hora); avisar uma vez só (rejeitado na revisão: o aviso some e o desenho atrasa). O drift segue recusado no commit e no push. Detalhe em F-SDD-TOOLING-V1 v0.3.0.
- 2026-12-04 (b): o lint das specs vai até R7: o teste de cada AC é evidência conferida (existe, cita a AC, tem asserção), com recusa em approved e lembrete contínuo em in_review. Alternativa: exigir o teste já em in_review (rejeitada: o teste é código e só pode nascer depois do G1). Detalhe em F-SDD-TOOLING-V1 v0.4.0.
