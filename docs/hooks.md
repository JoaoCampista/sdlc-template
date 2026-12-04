# Hooks: contrato, cobertura e limites

Configuração do Claude Code: .claude/settings.json. Dependências: Bash e Python 3.9+; lint-all também usa jq. O setup instala wrappers Git versionados por scripts/sdd/install-git-hooks.sh. Não copie arquivos à mão para .git/hooks.

| Evento | O que confere | Resposta |
|---|---|---|
| SessionStart | Produto/feature ativa, drift, fechamento anterior e escapes | Contexto curto; não instala nem executa serviços |
| UserPromptSubmit | O que as cobranças do fim do turno têm em aberto | Contexto para o agente a cada pedido; nunca bloqueia; vazio sem pendência |
| PreToolUse Edit/Write/MultiEdit/NotebookEdit | Caminho real; spec ativa; índice gerado; Git/enforcement | Objeto JSON com deny/ask ou objeto vazio |
| PreToolUse Bash e Monitor | Escritas simples, escritores do ecossistema (gerador, gerenciador de pacotes, formatador que reescreve), alguns comandos Git/destrutivos, execução opaca | deny/ask ou objeto vazio; não executa o comando inspecionado |
| PostToolUse Edit/Write/MultiEdit | Lint do documento e reconstrução do índice | Falhas propagadas com exit 2, diagnóstico stderr |
| PostToolUse Edit/Write/MultiEdit (adaptador) | Comandos do projeto (post_edit) no arquivo de código editado | Nunca bloqueia; falha, teto ou comando ausente voltam ao agente como contexto; inerte sem configuração |
| PreToolUse Edit/Write (revisor) | Caminho real da escrita do spec-reviewer | deny fora da memória dele e da cópia de mutação |
| PreToolUse SendMessage | Destino da mensagem de um subagente | deny se não for "main" |
| Pre/PostToolUse Agent, Task, SendMessage | Pedido a um subagente de papel | Sem decisão; grava a marca quando o pedido rodou |
| Stop | Drift, sequência de commits sem specs e evidência de teste da spec ativa | Drift: block uma vez. Sequência sem specs: aviso (modes.reconciliacao). AC da spec ativa em in_review sem teste como evidência: aviso (modes.testes) |
| Stop (governança) | Product-spec, Constitution e clarificações desde a marca | Aviso ao humano por padrão (modes.governanca); sem achado, a marca avança |
| Stop (papéis) | Caminhos de cada papel desde o último pedido ao subagente | Aviso por padrão (modes.papeis); inerte sem caminhos em harness.json |
| Stop (infra) | IaC commitada depois do último apply registrado | Aviso por padrão (modes.infra); inerte sem raízes |
| Git pre-commit | Specs e índice de snapshot do stage, com validators staged | Falha impede commit |
| Git prepare-commit-msg | Spec ativa presente no stage | Atualiza Spec-Hash e preserva refs adicionais |
| Git commit-msg | Conventional Commits | Falha impede commit |
| Git pre-push | Snapshots das revisões locais anunciadas no protocolo Git | Falha impede push; exclusão de ref não tem árvore para validar |

Todos passam por .claude/hooks/_run.sh, que grava uma linha por rodada em .sdd/harness/ (decisão, motivo mascarado, alvo, tempo). O registro é medição local, fora do Git: não é trilha de auditoria nem guarda o comando. `make harness` lê.

## Configuração do projeto

.claude/harness.json (é enforcement: só a sessão principal edita):

| Chave | Conteúdo | Vazio significa |
|---|---|---|
| roles.NOME.paths | Pathspecs do Git cujo desenho o subagente NOME mantém; `pedido` é o texto do bloqueio | A trava do papel fica inerte |
| infra_roots | `{name, dir, exclude?, suffixes?}` por raiz de IaC | A trava de infra fica inerte |
| fences | `{name, run (argv), paths}`: as travas que `make junction-check` roda quando um arquivo dos caminhos muda | Nada roda na junção |
| long_runs | Alvos do make que não podem ir num pipe sem tee | Usa o padrão |
| modes | `bloqueia` ou `avisa` para drift, reconciliacao, governanca, papeis, infra, testes (fim do turno) e tasks (push) | Só o drift bloqueia; o resto avisa |
| writers | Comandos do projeto que escrevem código, cada um uma lista (programa e subcomando), além dos que o guard já conhece | Só a lista embutida |
| post_edit | `{name, match (padrões), run (argv, com {file}), timeout?}`: comandos que rodam no arquivo de código editado | Nada roda depois da edição |

### Modos: o que bloqueia e o que avisa

Uma cobrança do fim do turno custa um turno inteiro cada vez que bloqueia. O projeto de origem mediu isso e deixou no fim do turno só o aviso, com a recusa no commit, no push e na entrada. O template segue o mesmo padrão: o drift bloqueia uma vez (e o pre-commit e o pre-push o recusam em qualquer modo); reconciliação, governança, papéis, infra e tasks avisam. O aviso não se cala enquanto a pendência existir: vai ao humano como mensagem em toda parada, ao agente a cada pedido (UserPromptSubmit) e ao bloco de estado de cada sessão. No projeto de origem é assim que o desenho defasado se mantém à vista durante semanas de sessão. Para bloquear, declare o modo:

```json
{ "modes": { "papeis": "bloqueia", "governanca": "bloqueia" } }
```

No modo que bloqueia, o mesmo achado bloqueia uma vez e depois só informa, também em turnos seguintes; achado novo bloqueia de novo (registro em .sdd/stop-seen/, escrito só pelo harness). O que a trava não conseguiu ler (Git ilegível, configuração inválida, marca fora do histórico) bloqueia em qualquer modo, uma vez.

### O teste de cada AC como evidência

O `@test:` de uma AC não é só um caminho. O lint lê o arquivo apontado e confere três coisas: ele existe (R5), cita o identificador da AC (R6) e tem ao menos uma asserção (R7).

- **Citar a AC:** `AC-2` num comentário, docstring ou título do caso (`it('AC-2 recusa valor negativo', …)`); num nome de função, que não aceita hífen, `test_AC_2_…` ou `test_ac_2` também contam. `AC-2` não é `AC-20`, `AC-2b` nem `TAC-2`.
- **Asserção:** as formas das bibliotecas comuns (`assert…`, `expect(…)`, `.should`, `shouldBe`, `XCTAssert…(`, `#expect`, `t.Fatal(`, `pytest.raises`, `self.fail(`, `require.NoError(`, `refute`, `[ … ]` de shell e bats, doctest), fora de linha de comentário. Se a biblioteca do projeto usa outra forma, declare em `.claude/harness.json`: `{"assertions": ["\\bcheck_that\\("]}` (expressões regulares).
- **O caminho:** `@test:` é o arquivo; um sufixo de caso (`arquivo::caso`, `arquivo#L10`, `arquivo:12`) é ignorado. São lidos no máximo 2 MB do arquivo.

| Estado da spec | Falta de evidência |
|---|---|
| draft | nada: código está negado de qualquer jeito |
| in_review | aviso a cada edição da spec; pendência da spec ativa a cada pedido, a cada sessão e no fim do turno (`modes.testes`, avisa por padrão) |
| approved | recusa no lint, no commit e no push |

Em `in_review` não é recusa porque o teste também é código: só pode ser escrito depois do G1. A conferência é de forma. Ela fecha os atalhos mais óbvios (teste que não existe, arquivo vazio, lembrete em comentário, arquivo que não cita a AC) e para aí. Não diz se o teste prova o comportamento, não distingue a `AC-2` desta feature da `AC-2` de outra citada no mesmo arquivo, e aceita uma asserção escrita dentro de uma string: isso continua com a revisão e com a contraprova (AGENTS.md, Regra 2).

No modo `testes: bloqueia`, o texto da pendência lista as lacunas; cada AC resolvida muda o texto e o fim do turno bloqueia de novo, uma vez, até não sobrar lacuna.

**Ao atualizar um projeto que já tem specs approved:** a partir desta versão o commit e o push recusam a spec approved cujo teste não cita a AC ou não tem asserção reconhecida, e uma só delas recusa todo commit. Antes de atualizar, rode `bash scripts/sdd/spec-lint-all.sh` com os scripts novos e acrescente a citação da AC nos testes apontados (um comentário basta); se a biblioteca de testes não for reconhecida, declare `assertions`.

### Profundidade da spec (avisos na spec in_review)

A spec está pronta para o G1 quando quem implementa não precisa decidir comportamento (AGENTS.md, Regra 6). O lint aponta três sinais baratos de spec rasa. São avisos, nunca recusa. O R8 e o R10 falam na spec `in_review`; o R9, no design aplicável em `draft` ou `in_review`. Depois do aceite se calam:

| Aviso | O que ele vê | O que fazer |
|---|---|---|
| R8 | O teste apontado por uma AC cita uma AC que nenhuma spec que aponta para ele tem | Rótulo errado: corrija. Comportamento testado sem AC: acrescente a AC |
| R9 | O design.md aplicável não tem linha, na seção Estado por estado, para carregamento, vazio ou erro | Descreva o estado, ou escreva "não se aplica" com o motivo |
| R10 | Nenhuma AC da spec fala de erro, recusa ou limite | Escreva as ACs do que dá errado; só o caminho feliz está descrito |

São heurísticas de forma. O R8 conta como citação qualquer texto do arquivo de teste com cara de AC, inclusive dado de fixture, e não vê o rótulo emprestado de uma AC que existe. O R10 lê cada AC com os seus subitens, procura palavras (erro, recusa, limite, bloqueio, máximo, não, sem, "responde 404" e parecidas, em português e inglês) e se satisfaz com uma. O R9 lê as linhas de tabela (sem o cabeçalho), os itens de lista e os subtítulos da seção, não o parágrafo de orientação do modelo; o nome do estado precisa aparecer ("carregando", "vazio", "erro" ou "falha"). O R8 reconhece o mesmo arquivo de teste mesmo que duas specs escrevam o caminho de formas diferentes. O que eles não veem é do checklist de .claude/rules/specs.md e da revisão.

### Aviso de desenho defasado (tela e arquitetura)

Liste em roles os caminhos cujo desenho cada papel mantém. Quando eles mudam depois do último pedido ao subagente, o fim do turno avisa "MUDOU sem o design" (ou o arquiteto) com o pedido a fazer, o lembrete volta a cada pedido e o bloco da sessão repete em "Desenho atrasado", até o subagente ser chamado. Depois do bootstrap, a sessão também acusa o papel sem caminhos, porque o aviso dele está desligado.

```json
{ "roles": { "design": { "paths": ["apps/web/src"], "pedido": "conferir a referência visual e o design.md contra a tela que mudou" },
             "arquiteto": { "paths": ["apps/api/src", "packages", "infra"], "pedido": "atualizar os diagramas de arquitetura" } } }
```

### Escritores do ecossistema e adaptador pós-edição

O guard Bash trata como escrita em código, além das formas simples do shell: geradores (create, init, new, degit, cookiecutter), mudanças no manifesto (add, remove, install com pacote, update) e formatadores que reescrevem (prettier --write, eslint --fix, black, ruff format, gofmt -w), também atrás de npx, dlx e exec. Sem spec ativa, nega; com spec, passa. O que só lê ou executa passa (test, run, build, install pelo lockfile, --check). A lista é heurística e cresce em writers: `[["make", "scaffold"]]`.

O adaptador pós-edição roda o formatador ou o lint do projeto no arquivo editado. Nunca bloqueia; o erro volta ao agente. Exemplo para uma stack com gerenciador de pacotes (os comandos são do projeto, não vêm no template):

```json
{ "post_edit": [ { "name": "formato", "match": ["*.ts", "*.tsx"], "run": ["npx", "prettier", "--write", "{file}"], "timeout": 20 },
                 { "name": "lint", "match": ["apps/*/src/*"], "run": ["npx", "eslint", "{file}"] } ] }
```

Um formatador que reescreve o arquivo muda o disco depois da edição: o agente relê o arquivo antes da edição seguinte. O adaptador só roda em arquivo de código dentro do repositório; specs, docs, o enforcement e notebooks ficam fora. O comando roda num grupo próprio de processos, e o teto o encerra com os filhos. O Monitor passa pelo guard Bash quando leva um comando; o que só observa um socket não tem shell para conferir.

.claude/deploy-stage.json: `{"stage": "desenvolvimento"}` liga o estágio em que o guard não pergunta; ausente ou qualquer outra coisa é beta. O arquivo não vem no template, e criá-lo ou mudá-lo pede o humano.

O script de apply do projeto chama `bash scripts/sdd/infra-sync.sh mark PASTA` depois de um apply que deu certo; sem isso a trava de infra só destrava por ack.

## Codex

`make codex-hooks` grava .codex/hooks.json apontando para scripts/sdd/codex-hook.sh, que traduz SessionStart, Bash, apply_patch e Stop para os mesmos guards (como agent_type "codex": nunca edita o enforcement) e transforma pergunta em negação. Um hooks.json diferente é preservado. A tradução é testada com fixtures; o disparo no cliente real é verificação de adoção, não coberta aqui.

## O que isso não prova

- O lint lê um subconjunto de frontmatter (campos escalares de primeiro nível; listas inline são mantidas como texto). Não é um parser YAML geral nem um avaliador semântico de ACs. Use os formatos dos templates.
- Drift compara os documentos canônicos e seus metadados/hashes; não compara a intenção da spec com cada linha de código.
- Spec ativa válida não prova que a edição está dentro de suas ACs nem autentica aprovação humana. A revisão continua necessária.
- Guard Bash não é sandbox, não executa expansão de shell e não lê todos os scripts. Comandos opacos e construções dinâmicas detectadas pedem avaliação; flags alternativas, programas personalizados e ferramentas MCP podem exigir cobertura adicional. Use permissões nativas do cliente e os checks Git/CI.
- Hooks de .claude não são instalados automaticamente no Codex ou em outro cliente; o adaptador do Codex é opcional. Nenhum adaptador de MCP da stack é presumido.
- As travas do Stop comparam caminhos e marcas, não o conteúdo do desenho: chamar o subagente avança a marca mesmo que ele erre. O "conferido" registra o motivo, não o prova.
- A identificação de subagente depende de agent_id/agent_type no payload do cliente, e a cópia de mutação do revisor depende de scratchpad_dir; sem esses campos o guard nega a mais, nunca a menos, no revisor, mas trata a chamada como sessão principal nos demais.
- O spec-reviewer "só lê" por guard apenas em Edit/Write; pelo Bash vale o guard Bash comum e o texto do agente.
- O estágio de desenvolvimento troca pergunta por registro: é para ambiente sem dado real. O guard não sabe o que há no ambiente.
- A validação executa scripts versionados do snapshot. Como CI/testes normais, não é isolamento para código hostil; revise mudanças nos próprios validators.
- Git hook local pode ser contornado por uma pessoa. CI e revisão do PR também importam.

## Verificar adoção

1. `make setup` e `make doctor` na raiz. Setup funciona com .git diretório ou arquivo de worktree; recusa hook de terceiro/core.hooksPath sem mexer neles.
2. Abra uma nova sessão do Claude Code na raiz. Confira o contexto “Estado SDD” e o cadastro dos hooks no cliente. Executar /sdd-status à mão só testa o script.
3. Sonda inofensiva no Bash do cliente: `git add -f __hook_probe_inexistente__`. Com guard deve haver deny antes do Git; erro de pathspec sozinho indica que o guard não bloqueou. O comando não deve apontar arquivo existente.
4. Em clone temporário, exercite Write sem spec, mudança em harness (ask), PostToolUse e Stop. Registre versão do cliente, evento e saída; não diga que smoke real passou só porque testes unitários passaram.

A referência de formatos é a [documentação oficial de hooks do Claude Code](https://code.claude.com/docs/en/hooks); escopo de arquivos está em [settings](https://code.claude.com/docs/en/settings), consultados em 2026-10-26. Configurações gerenciadas pelo ambiente podem adicionar restrições.

## Contraprovas reproduzíveis

`make test-mutations` trabalha em cópias temporárias: remove o guard, quebra o JSON do Stop, adiciona timestamp ao índice e remove a validação do stage. Cada caso exige que a regressão correspondente detecte o defeito. Isso testa as proteções concretas, não certifica o sistema inteiro.

## Extensões

Após ADR-002, acrescente formatador e MCPs da stack com testes do matcher e do payload real. Ferramenta sem caminho pode alterar código/configuração: não presuma que seja leitura. Formatação deve falhar de modo visível, sem engolir erro.

Escape SDD_ALLOW_TRIVIAL só para sessão excepcional iniciada pelo humano, com mudança trivial já coberta e registro do motivo. Não o coloque no template ou ligue por iniciativa do agente. A sessão anuncia seu uso.
