---
id: F-SDD-TOOLING-V1
kind: feature_spec
title: Base reutilizável de templates e governança
parent: PROD-001
version: 0.5.1
status: in_review
risk_tier: limited
data_classification: public
owners: [maintainers]
slo: { deterministic_checks: true }
deps: []
related_adrs: [ADR-001]
issue: none
last_updated: 2026-12-04
spec_hash: pending
status_history:
  - { version: 0.2.0, status: in_review, date: 2026-10-26, note: "escopo solicitado pelo mantenedor: absorver melhorias do uso real, preservando produto e stack em aberto; não é aprovação final" }
  - { version: 0.2.0, status: in_review, date: 2026-11-12, note: "pedido do mantenedor em 2026-11-12 (absorver todo o conceito do harness do projeto de origem: hooks, agentes, tudo que funciona lá): registro de cada rodada, travas de governança no Stop, papéis, estágio, time e adaptador do Codex (AC-9 a AC-16); não é aprovação final" }
  - { version: 0.3.0, status: in_review, date: 2026-12-04, note: "pedido do mantenedor em 2026-12-04 (\"oq podemos colocar de melhorias no harness do template? faça isso com uma pr nele\"; \"uma coisa que funciona muito la, avisar sobre design q precisa mexer no figma, arquitetura q ficou defasada sabe? isso estamos contemplando?\"; \"nao é so no final que o sistema avisa hoje no spectrolite. [...] ele ta o tempo todo lembrando o sistema de algo defasado\"): modos das cobranças, achado repetido, escritores do ecossistema, adaptador pós-edição e adoção (AC-17 a AC-21); não é aprovação final" }
  - { version: 0.4.0, status: in_review, date: 2026-12-04, note: "pedido do mantenedor em 2026-12-04 (\"ele ta validando corretamente criterios de aceite, testes, ?\"; diante das três lacunas mostradas, \"faz esses ajustes\"): o teste de cada AC conferido como evidência (AC-22); não é aprovação final" }
  - { version: 0.5.0, status: in_review, date: 2026-12-04, note: "pedido do mantenedor em 2026-12-04, depois de um ensaio de ponta a ponta do método (\"oq vc acha q precisa reforçar no agents md e claude md pra dar a profundidade das specs em .specs\"; diante da proposta, \"faz isso\"): critério de spec pronta para o G1, relato das decisões tomadas sem a spec e três avisos de profundidade no lint (AC-23); não é aprovação final" }
  - { version: 0.5.1, status: in_review, date: 2026-12-04, note: "consertos da revisão adversarial da v0.5.0, dentro do mesmo pedido: o R9 só fala no design em draft ou in_review; custo linear; o mesmo arquivo com caminhos escritos de formas diferentes; a AC lida com os subitens; toda AC segue com teste (a conferência visual é evidência a mais); um destino só para a decisão tomada sem a spec; não é aprovação final" }
---

# F-SDD-TOOLING-V1 — Ferramentas do próprio template

Esta feature descreve o método distribuído, não o produto que o usuário criará. O bootstrap do PROD-001 continua pendente.

## WHAT/HOW
### WHAT
Novos usuários recebem templates de spec e design, instruções coerentes e verificações reproduzíveis sem dados, infraestrutura ou decisões do projeto de origem.
### HOW
Shell portátil para os comandos; Python 3 (biblioteca padrão) para caminhos, JSON, inspeção conservadora de comandos e testes do tooling. Isso não escolhe a linguagem do produto. Sem instalar pacotes ou plugins automaticamente.

Desde a v0.2.0: scripts/sdd/harness.py (runner, relatório, veredito, estágio, junção), scripts/sdd/sync.py (governança, papéis, infra, tasks, painel), scripts/sdd/codex.py (adaptador) e .claude/hooks/team.py (travas do Stop, marca de papel, mensagens e revisor). O que é do projeto (caminhos de cada papel, raízes de IaC, travas da junção, alvos longos) mora em .claude/harness.json, vazio até o bootstrap; o estágio em .claude/deploy-stage.json, ausente por padrão. Os papéis produto, design, arquiteto e juridico são subagentes sem ferramenta de design, nuvem ou lei fixas.

Desde a v0.3.0: cada cobrança do fim do turno e a das tasks no push tem um modo em .claude/harness.json (modes); só o drift bloqueia por padrão, porque o commit e o push já o recusam, e o resto avisa em toda parada, a cada pedido e a cada sessão, sem prender o turno. O guard Bash conhece os escritores comuns dos ecossistemas (gerador, gerenciador de pacotes, formatador que reescreve) e o projeto amplia a lista (writers). Um lembrete a cada pedido (UserPromptSubmit) leva ao agente o que as cobranças têm em aberto. Um adaptador pós-edição (post_edit) roda o formatador ou o lint do projeto no arquivo editado, só como aviso. Nada disso escolhe a stack: as listas vêm vazias ou genéricas.

Desde a v0.4.0: o @test de cada AC é evidência conferida, não só um caminho. O lint lê o arquivo apontado: existe, cita a AC e tem asserção. Como o teste também é código e só pode ser escrito com a spec em in_review, a falta só é recusa na spec approved; antes disso é aviso e pendência da spec ativa. A conferência é de forma: se o teste prova o comportamento continua sendo da revisão.

Desde a v0.5.0: a spec tem um critério de pronta para o G1 (quem implementa não precisa decidir comportamento), escrito na lei, no checklist das specs e nos modelos; o construtor relata as decisões que tomou sem a spec, e elas voltam à spec. O lint aponta, sem nunca recusar, três sinais baratos de spec rasa: na spec in_review, teste que cita AC inexistente e spec só com o caminho feliz; no design em draft ou in_review, a falta dos estados de toda tela. São heurísticas de forma; a profundidade é do checklist e da revisão.

## User Stories
- **US-1.** Como usuário do template, quero começar com produto e stack indefinidos e saber quais controles estão ativos.
- **US-2.** Como mantenedor, quero que uma alteração inválida seja detectada pelo seu efeito, inclusive com stage diferente do disco.

## Acceptance Criteria
- **AC-1.** Setup repetido preserva spec ativa e identidade, aceita worktree, não cria commit nem sobrescreve hooks de terceiros. @test:scripts/tests/test_tooling.py
- **AC-2.** Índice determinístico preserva bytes/mtime sem mudanças; IDs duplicados e dados inválidos falham sem substituir índice válido; drift detecta remoção, adição e alteração. @test:scripts/tests/test_tooling.py
- **AC-3.** Guard de edição exige spec in_review/approved, resolve symlinks/cwd, protege o índice e pede revisão do enforcement; entrada inválida falha com exit 2. @test:scripts/tests/test_hooks.py
- **AC-4.** Guard Bash identifica escritas simples, bypass de hooks e comandos destrutivos; comandos opacos pedem avaliação, sem alegar ser sandbox. @test:scripts/tests/test_hooks.py
- **AC-5.** Stop emite exatamente um objeto JSON, bloqueia drift/iteração sem spec e evita repetição infinita; PostToolUse propaga falhas do índice. @test:scripts/tests/test_hooks.py
- **AC-6.** Pre-commit confere snapshot do stage; trailer usa hash staged, inclusive amend; pre-push confere as revisões enviadas. @test:scripts/tests/test_tooling.py
- **AC-7.** Templates incluem design independente de plataforma, tasks com evidência e handoff; lint aceita design e rejeita artefatos inválidos. @test:scripts/tests/test_tooling.py
- **AC-8.** Documentação distingue práticas incorporadas, padrões opcionais e escolhas do produto; configuração não contém caminhos pessoais, plugins ou permissões de stacks não escolhidas. @test:scripts/tests/test_hooks.py

- **AC-9.** Todo hook do settings roda por um runner que devolve a mesma saída e o mesmo código, falha fechado com hook ausente e grava uma linha por rodada (decisão, motivo mascarado, alvo, tempo; nunca o comando); o relatório mede intervenções, motivos e insistência, e linha ilegível é contada. @test:scripts/tests/test_harness.py
- **AC-10.** O estágio declarado decide o que pedia o humano: fora de desenvolvimento, pergunta; em desenvolvimento, o irreversível é negado com o motivo e o resto passa com registro; arquivo ausente ou inválido vale como o estágio que pergunta; trocar o estágio sempre pede o humano. @test:scripts/tests/test_harness.py
- **AC-11.** Rodada longa num pipe sem tee para arquivo é negada; make check grava o veredito (commit, resultado, o que falhou) e a sessão o mostra; a verificação da junção roda só as travas que leem arquivos mudados e falha fechada sem a base. @test:scripts/tests/test_harness.py
- **AC-12.** O Stop bloqueia documento de cima atrasado (status de feature sem o product-spec depois do bootstrap, ADR citada sem a Constitution, feature sem task aberta com clarificação aberta); marca ausente ou inválida bloqueia; o conferido se registra com motivo; clarificação aberta de spec in_review vira aviso na edição. @test:scripts/tests/test_team.py
- **AC-13.** Caminhos de um papel mudados depois do último pedido ao subagente dele bloqueiam o Stop; a marca só avança quando o pedido rodou; IaC commitada depois do último apply registrado bloqueia uma vez por achado; sem caminhos configurados, as duas travas ficam inertes. @test:scripts/tests/test_team.py
- **AC-14.** Subagente não edita o enforcement, só manda mensagem à sessão principal, e o revisor escreve só na própria memória e na cópia de mutação fora do repositório, pelo caminho real. @test:scripts/tests/test_team.py
- **AC-15.** O push que cita task de uma feature em commit de código sem mudar o tasks.md dela é recusado; os hooks Git passam pelo runner com registro. @test:scripts/tests/test_team.py
- **AC-16.** O adaptador do Codex traduz sessão, Bash, patch e Stop para os guards canônicos, transforma pergunta em negação e recusa payload ou gramática inválidos; o instalador preserva configuração diferente. @test:scripts/tests/test_harness.py

- **AC-17.** Cada cobrança do fim do turno (drift, reconciliação, governança, papéis, infra) e a das tasks no push tem um modo em .claude/harness.json, bloqueia ou avisa; sem configuração, só o drift bloqueia e as outras avisam sem nunca calar: o humano vê o aviso em toda parada enquanto a pendência existe, e o agente a recebe a cada pedido e no início de cada sessão; modo inválido, marca fora do histórico e erro interno falham fechados; o drift continua recusado no commit e no push em qualquer modo. @test:scripts/tests/test_team.py
- **AC-18.** No modo que bloqueia, o mesmo achado bloqueia uma vez e depois só informa, mesmo em turnos diferentes; achado novo bloqueia de novo e o registro some quando o achado some. @test:scripts/tests/test_team.py
- **AC-19.** O guard Bash trata gerador de projeto, gerenciador de pacotes que muda o manifesto e formatador que reescreve como escrita em código: sem spec ativa nega, com spec passa; o que só lê ou executa (teste, build, instalação pelo lockfile) passa; o projeto amplia a lista em .claude/harness.json. @test:scripts/tests/test_hooks.py
- **AC-20.** O adaptador pós-edição roda os comandos do projeto no arquivo de código editado que casa com o padrão, nunca bloqueia, devolve a falha ou o estouro do teto como aviso ao agente, não roda em arquivo livre, do enforcement ou de fora do repositório, e fica inerte sem configuração. @test:scripts/tests/test_harness.py
- **AC-21.** Um projeto configurado continua passando a suíte do tooling (a conferência da distribuição só vale com o bootstrap pendente); a marca ausente diz como iniciá-la; a sessão mostra o que cada papel tem pendente e, depois do bootstrap, o papel sem caminhos; o modelo de spec de uma página passa no lint. @test:scripts/tests/test_tooling.py
- **AC-22.** O teste apontado por uma AC é conferido como evidência: tem de existir, citar o identificador da AC e conter ao menos uma asserção. Numa spec approved, a falta é recusada pelo lint; numa spec in_review, vira aviso na edição e pendência da spec ativa, lembrada a cada pedido, a cada sessão e no fim do turno (modo testes, avisa por padrão; o que não pôde ser conferido bloqueia uma vez); o projeto declara as asserções da própria biblioteca; nenhuma mensagem alega que o teste prova a AC. @test:scripts/tests/test_tooling.py @test:scripts/tests/test_team.py
- **AC-23.** O lint aponta sinais de spec rasa, como aviso e nunca como recusa, nem quando não consegue ler. Na spec in_review: o teste apontado por uma AC que cita uma AC que nenhuma spec que aponta para o mesmo arquivo tem, seja qual for a grafia do caminho; e a spec em que nenhuma AC, lida com os seus subitens, fala de erro, recusa ou limite (o nome do arquivo de teste, um número solto e uma palavra que só contém "erro" não contam). No design aplicável em draft ou in_review: a falta de linha de tabela, item de lista ou subtítulo para carregamento, vazio ou erro na seção Estado por estado (o parágrafo de orientação e o cabeçalho das tabelas não contam, e "não se aplica" numa linha é resposta). Fora desses estados nenhum dos três fala; cada aviso chega ao agente uma vez, na edição do arquivo a que se refere. @test:scripts/tests/test_tooling.py

## Risks
Ver risks.md: heurística de shell, adoção indevida de regras específicas, falsa confiança nos testes, trava que prende o turno, registro com dado sensível, aviso que ninguém lê, comando do projeto rodando a cada edição e heurística de profundidade tomada por garantia.

## Out of scope
- Modificar o projeto de origem; copiar sua identidade, features, tokens, credenciais ou infraestrutura.
- Escolher stack do produto, instalar ferramentas, promover aprovação humana ou efetuar deploy/merge.

## NFRs
Testes herméticos em diretórios temporários; Bash 3.2+, Python 3.9+, Git e jq. Falha de verificação não vira sucesso.

## NEEDS_CLARIFICATION
- nenhum
