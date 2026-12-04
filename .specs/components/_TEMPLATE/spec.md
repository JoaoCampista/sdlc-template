---
id: C-<NOME>
kind: component_spec
title: <Título>
parent: F-<DOMINIO>-V1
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

# C-<NOME> — <Título>

## WHAT/HOW
### WHAT
<contrato técnico interno: interface, invariantes>
### HOW

## User Stories
- **US-1.** Como <consumidor interno>, quero <contrato>, para <…>.

## Acceptance Criteria
- **AC-1.** <…> @test:<path>

> O teste de cada AC cita o identificador dela (`AC-1` num comentário, docstring ou título do caso; `AC_1` num nome de função também conta) e tem asserção: o lint confere.

> Antes do G1, passe o checklist "Pronta para o G1" de .claude/rules/specs.md: quem implementa não deve precisar decidir comportamento.

## NFRs
Herdados da Constitution §3.

## Evolução
- v0.1.0: criação.

## NEEDS_CLARIFICATION
- nenhum
