---
id: PLAN-F-SDD-TOOLING-V1
kind: plan
title: Plano de evolução do tooling
parent: F-SDD-TOOLING-V1
version: 0.5.1
status: in_review
last_updated: 2026-12-04
---

## Estratégia
Extrair os contratos observados e implementar uma base menor, sem transplantar o guard específico de infraestrutura. Ampliar ADR-001; reservar ADR-002 para a stack do usuário.
## Arquivos tocados
AGENTS.md, CLAUDE.md, README.md, .claude/, .specs/, scripts/, Makefile, docs/ e CI.
## Passos
1. Templates e guias, com fonte e limites de cada aprendizado.
2. Regressões em fixtures, índice, hooks e setup.
3. Revisão adversarial independente, correções e postmortem.
## Verificação
make check; instalação e commits reais em repositórios temporários; contraprovas com corrupção, stage divergente e remoção de controles.

## Segunda leitura (v0.2.0, 2026-11-12)
Levar o conceito inteiro do harness de origem, não os scripts dele: cada controle vira uma função pequena em Python, com o que é do projeto em .claude/harness.json. Ordem: runner e registro; estágio e guard; travas do Stop; subagentes e papéis; tasks no push; adaptador do Codex; lei e guias. Fica fora o que é da stack de origem (IDE, nuvem, banco, ferramenta de desenho). Verificação: make check, make test-mutations, uma revisão adversarial somente leitura e postmortem.

## Terceira leitura (v0.3.0, 2026-12-04)
O projeto de origem mediu o custo das travas e, em 2026-11-29, tirou do fim do turno o que era caro ou repetido: a cobrança virou aviso e a recusa ficou no commit, no push e na entrada. Esta leitura traz essa lição como configuração (modes), com o padrão do que foi medido lá, e fecha lacunas vistas ao adotar o template numa stack com gerenciador de pacotes: escritores do ecossistema no guard, formatador ou lint pós-edição como aviso, suíte que continua verde depois de configurar o projeto e spec de uma página. Fica fora o que é da stack: nenhuma permissão, comando ou caminho de produto vem preenchido. Verificação: make check, make test-mutations com contraprova de cada controle novo e revisão adversarial somente leitura.

## Quarta leitura (v0.4.0, 2026-12-04)
O lint só conferia que cada AC apontava um caminho: teste inexistente passava em in_review e arquivo vazio passava até em approved. O @test passa a ser evidência conferida (existe, cita a AC, tem asserção), com recusa na spec approved e aviso mais lembrete contínuo na spec ativa em in_review, porque o teste também é código e nasce depois do G1. Verificação: make check, make test-mutations com contraprova de cada conferência e revisão adversarial somente leitura.

## Quinta leitura (v0.5.0, 2026-12-04)
Um ensaio de ponta a ponta (spec, tela, back, front e testes de uma feature pequena) mostrou onde a spec ficou rasa: o construtor decidiu comportamento que a spec não dizia, testou resposta sem AC própria e inventou estados de tela que o design não cobria. A resposta tem três partes: um critério de pronta para o G1, escrito na lei e num checklist curto; o relato das decisões tomadas sem a spec, que volta à spec; e três avisos do lint para o que é barato de ver (R8, R9, R10), só em in_review e sem recusa, porque são heurísticas. Não muda a Constitution: a §7 lista o que o lint rejeita, e estes só avisam.

v0.5.1, mesma data: a revisão adversarial achou o lint quadrático (a lista de ACs por teste era relida a cada spec), o R9 falando para sempre num design aceito e os modelos mandando escrever uma AC provada só por conferência visual, que o próprio lint recusa. Consertado: leitura única por rodada, R9 só no design em draft ou in_review, toda AC com teste e a captura como evidência a mais, e uma frase só, na Regra 6, para o destino da decisão tomada sem a spec.
