---
id: F-<DOMINIO>-V1
kind: feature_spec
title: <Título>
parent: PROD-001
version: 0.1.0
status: draft
risk_tier: limited
data_classification: internal
slo: {}
issue: none
owners: [<time>]
deps: []
related_adrs: []
last_updated: <YYYY-MM-DD>
spec_hash: pending
status_history:
  - { version: 0.1.0, status: draft, date: <YYYY-MM-DD>, note: "criação" }
---

# F-<DOMINIO>-V1 — <Título>

> Motivação em 2–3 linhas: qual problema, para quem, qual evidência.

## WHAT/HOW
### WHAT
<o que o sistema passa a fazer, em linguagem de produto>
### HOW
<mecânica: módulos tocados, fluxo, diagrama ASCII se ajudar; e as decisões que alguém erraria: normalização, onde se valida, limites, tempo e fuso, de onde vem a configuração, a fonte única de cada texto de tela>

## User Stories
- **US-1.** Como <papel>, quero <ação>, para <valor>.

## Acceptance Criteria
- **AC-1.** <comportamento observável, verificável> @test:<path do teste na convenção da stack>
- **AC-2.** <erro/limite> @test:<path do teste na convenção da stack>

> O teste de cada AC cita o identificador dela (`AC-1` num comentário, docstring ou título do caso; `AC_1` num nome de função também conta) e tem asserção: o lint confere. O `@test:` é o caminho do arquivo.

> Antes do G1: cada resposta e cada erro do contrato tem a sua AC; cada AC diz o efeito e o que não pode mudar; a AC provada por conferência visual, e não por teste, diz isso e aponta o design.md. Comportamento que o teste cobre sem AC é lacuna desta lista.

## Risks
Resumo; detalhes em `risks.md`.

## Out of scope
- <explícito>

## NFRs
Herdados da Constitution §3. Overrides: <nenhum | ADR-NNN>.

## NEEDS_CLARIFICATION
- nenhum
