---
id: RISK-F-SDD-TOOLING-V1
kind: risks
title: Riscos da evolução do template
parent: F-SDD-TOOLING-V1
version: 0.5.1
status: in_review
last_updated: 2026-12-04
---

| ID | Sev | Risco | Mitigação | Status |
|---|---|---|---|---|
| R-1 | ALTO | Tratar análise de shell como fronteira de segurança | Documentar limites; pedir avaliação para execução opaca; permissões nativas e revisão | mitigado |
| R-2 | MÉDIO | Herdar decisões e dados do projeto de origem | Base sem stack; padrões específicos só como guias; revisão do diff | mitigado; ver postmortem |
| R-3 | ALTO | Testes verdes sem cobrir o efeito | Contraprovas, stage divergente, parsing JSON e revisão independente | mitigado; ver postmortem |
| R-4 | MÉDIO | Trava do Stop prende o turno sem saída (marca ausente, achado que só o humano destrava) | Desde a v0.3.0 as cobranças avisam por padrão; no modo que bloqueia, o mesmo achado bloqueia uma vez (.sdd/stop-seen) e a segunda parada só informa; conferido com motivo registrado; inertes sem configuração | mitigado; testes em test_team.py |
| R-5 | MÉDIO | Registro do harness guarda comando, segredo ou conteúdo | O registro por rodada leva decisão, alvo e motivo mascarado e cortado; o de auto-aprovação, só o nome do programa e o motivo; nunca o comando; .sdd fora do Git | mitigado; testes do registro e da auto-aprovação |
| R-6 | MÉDIO | Estágio de desenvolvimento ligado onde há dado real | Ausente por padrão; trocar pede o humano por Edit e é negado pelo shell em desenvolvimento; a sessão anuncia o estágio | mitigado; decisão de ligar é do projeto |
| R-7 | BAIXO | Adaptador do Codex e payload do scratchpad do revisor dependem do runtime do cliente | Tradução testada com fixtures; disparo real fica como verificação de adoção | aberto; smoke no cliente real |
| R-8 | MÉDIO | Cobrança rebaixada a aviso deixa de ser lida e o documento de cima ou o desenho atrasam | O aviso não se cala: toda parada (humano), todo pedido e toda sessão (agente); o projeto escolhe bloquear em modes; o drift segue recusado no commit e no push | mitigado; decisão de bloquear é do projeto |
| R-9 | MÉDIO | Comando do adaptador pós-edição roda a cada edição: custo, travamento ou efeito inesperado | Vazio por padrão; mora no enforcement, que só a sessão principal edita; teto de tempo; nunca bloqueia; só arquivo de código dentro do repositório | mitigado; testes em test_harness.py |
| R-10 | BAIXO | Lista de escritores do ecossistema incompleta ou larga demais | Heurística declarada, como o resto do guard; ampliável em writers; o que só lê tem caso de contraposição | aberto; cresce com o uso |
| R-11 | MÉDIO | Conferência de forma tomada por prova: o teste cita a AC e tem asserção, mas não testa o comportamento | A spec e os guias dizem que a conferência é de forma e listam o que ela não vê (asserção numa string, AC de outra feature no mesmo arquivo, biblioteca fora da lista até o projeto declarar assertions); a prova do efeito continua com o spec-reviewer e com a contraprova (AGENTS.md, Regra 2) | aberto; limite declarado |
| R-12 | MÉDIO | Projeto que atualiza o tooling tem spec approved antiga recusada no commit | Nota de atualização em docs/adoption.md e docs/hooks.md, com o comando que lista o que anotar; um comentário com a AC resolve | mitigado por documento; sem modo de transição |
| R-13 | MÉDIO | Aviso de profundidade tomado por garantia, ou ruidoso a ponto de ser ignorado: o R8 lê dado de fixture como citação e não vê rótulo emprestado de AC que existe; o R10 se satisfaz com uma palavra | Só aviso, só enquanto a spec ou o design ainda mudam; os guias dizem o que cada um não vê; o critério de pronta para o G1 e a lista de decisões sem a spec ficam com o checklist e o spec-reviewer | aberto; medir o ruído no uso |
