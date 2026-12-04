---
id: F-<DOMINIO>-V1
kind: feature_spec
title: <Título>
parent: PROD-001
version: 0.1.0
status: draft
risk_tier: limited
owners: [<time>]
deps: []
related_adrs: []
last_updated: <YYYY-MM-DD>
spec_hash: pending
status_history:
  - { version: 0.1.0, status: draft, date: <YYYY-MM-DD>, note: "criação" }
---

# F-<DOMINIO>-V1 — <Título>

> O modelo de uma página, para a feature que cabe numa tela. Se não couber, a feature é grande demais para uma spec
> só, ou há história onde deveria haver regra: use o modelo completo (spec.md, plan.md, tasks.md, risks.md).
> O plano e os riscos ficam nesta página; o tasks.md continua, com uma linha por fatia, e o design.md quando há tela.

## WHAT/HOW
### WHAT
<três linhas: o que a pessoa passa a ver ou a conseguir fazer>
### HOW
<só o que não é óbvio: o contrato novo, as decisões que alguém erraria (normalização, onde se valida, limites, tempo e fuso, de onde vem a configuração, a fonte única de cada texto de tela), o que fica de fora de propósito; "sem ADR" quando segue padrão já decidido>

## Fatias
Cada fatia cabe em poucas horas, entra sozinha e deixa o sistema funcionando. A primeira é o caminho mais curto que
alguém consegue ver.

| Fatia | O que se vê | ACs |
|---|---|---|
| 1 | <o caminho mais curto> | AC-1 |
| 2 | <erro e limite> | AC-2 |

## User Stories
- **US-1.** Como <papel>, quero <ação>, para <valor>.

## Acceptance Criteria
- **AC-1.** <o efeito observável, não a forma: o estado, a resposta, a decisão> @test:<path do teste na convenção da stack>
- **AC-2.** <erro/limite> @test:<path do teste na convenção da stack>

> O teste de cada AC cita o identificador dela (`AC-1` num comentário, docstring ou título do caso; `AC_1` num nome de função também conta) e tem asserção: o lint confere. O `@test:` é o caminho do arquivo.

> Antes do G1: cada resposta e cada erro do contrato tem a sua AC; cada AC diz o efeito e o que não pode mudar; a AC provada por conferência visual, e não por teste, diz isso e aponta o design.md. Comportamento que o teste cobre sem AC é lacuna desta lista.

## Risks
<um a três, numa linha cada, com a mitigação>

## Out of scope
- <explícito>

## NFRs
Herdados da Constitution §3. Overrides: <nenhum | ADR-NNN>.

## NEEDS_CLARIFICATION
- nenhum
