# Ajustes arquivados (NÃO carregado no prompt)

Regras que saíram do `ajustes_aprendidos.md` em 08/11/2026, copiadas sem alteração para nada se perder. Dependem dos agentes ou descrevem comportamento que mudou. Reavaliar cada uma.

## Dependem dos agentes

- (08/09/2026 19:25) Ferramentas MCP seguem o padrão de nome mcp_<servidor>_<ferramenta>. Exemplos: abrir URL no navegador = mcp_navegador_browser_navigate (parâmetro url); tools do GitHub = mcp_github_*. Quando não souber o nome exato de uma ferramenta, consulte o agente capacidades ANTES de tentar nomes às cegas.
  (O padrão de nome foi mantido na skill `ambiente-do-projeto`; só a parte "consulte o agente capacidades" saiu.)

- (08/09/2026 19:25) Sempre que cometer um erro bobo ou descobrir a forma correta de executar algo (nome exato de ferramenta MCP, padrão de uso, procedimento certo), registre o aprendizado de forma permanente na mesma conversa — editando `core/prompts/ajustes_aprendidos.md` e/ou atualizando `core/prompts/CAPACIDADES_ATUAIS.md` via agente capacidades. Não basta acertar na hora e esquecer.

- (27/10/2026 23:48) CUSTO DE TOKENS — decisão de arquitetura: o agente `orquestrador` (que chama desenvolvedor com até 60 iterações + revisor) custa de 5 a 10x mais tokens que a própria AILA escrevendo o código direto. Usar `orquestrador` APENAS para projeto grande, com muitas etapas e necessidade de auditoria independente. Para tarefa pequena e bem especificada (2 ou 3 arquivos, molde já pronto), a AILA escreve direto e roda o teste ela mesma. O Sr Luan paga os tokens e controla o orçamento — quando ele sinalizar preocupação com gasto, priorizar sempre o caminho mais barato e propor parar / salvar estado.
  (A frase final sobre custo e orçamento foi mantida no prompt.)

- (31/10/2026 16:50) AUDITORIA DE ARQUIVO MONSTRO — NUNCA DELEGAR: mandar um arquivo de milhares de linhas (ex: MainActivity.java com 5.204 linhas) para `revisor` ou `orquestrador` queima milhões de tokens e volta vazio (cada iteração reenvia o histórico inteiro; o contexto cresce quase quadraticamente). Regra: auditoria/leitura de arquivo grande é SEMPRE feita pela própria AILA, fatiada por região, com no máximo uma leitura por bloco de resposta. Antes de ler, mapear a estrutura (nomes de métodos, threads, pontos de áudio/rede) e ler só as regiões suspeitas. Delegação a agente caro só para projeto multi-arquivo com necessidade real de auditoria independente.

## Descrevem comportamento que mudou

- (28/10/2026 21:25) SKILLS NÃO SE CARREGAM SOZINHAS: no system prompt só aparece o índice (nome + caminho do SKILL.md); o conteúdo só entra no contexto se eu decidir abrir com `ler_arquivo_sistema`. Skill é rede de segurança, não garantia — por isso regra de atrito diário (ler antes de editar, agrupar chamadas) mora aqui em `ajustes_aprendidos.md`, e não dentro de uma skill.
  (A ideia foi mantida: o cabeçalho do novo `ajustes_aprendidos.md` explica que o conteúdo da skill só entra se eu abrir, e as regras de atrito diário continuam no prompt.)

- (31/10/2026 16:50) NÃO DISPARAR MUITAS LEITURAS NO MESMO BLOCO: 10 leituras de 90 linhas vieram TODAS truncadas (~4.500 chars cada) porque o retorno do bloco é cortado no total — pagamento cheio, conteúdo cortado. Ler uma faixa por vez, com faixa maior (200+ linhas), para o retorno sair inteiro.
  (A "faixa de 200+ linhas" contraria a ler_arquivo_sistema nova, que devolve até ~3.600 caracteres e indica de onde continuar. Substituída por "uma faixa por vez, seguindo o rodapé".)

## Fundidas (não arquivadas, só para rastreio)

- CRLF no `editar_arquivo`: entradas de 29/10 e 31/10 fundidas em uma.
- "Tool nova exige schema, função e seletor": entradas de 31/10 e 04/11 fundidas na skill `ambiente-do-projeto`.
- "Não afirmar disponibilidade de tool por suposição": entradas de 01/11, 04/11 (duas) fundidas em uma.
- Comunicação durante a execução: entradas de 31/08, 01/11 e 04/11 22:15 fundidas em uma.

## Saíram do regras.md (08/11/2026)

- Seção "Manutenção": quando o Sr Luan pedisse "atualize suas capacidades" (ou "o que você sabe fazer agora"), usar `delegar_para_agente(agente="capacidades", tarefa="...")`, que gera/atualiza `core/prompts/CAPACIDADES_ATUAIS.md` (lista de tools/agentes/skills/MCPs ativos).
- Seção "Atualização completa do sistema": "se atualize", "atualize tudo", "atualize o sistema" → `delegar_para_agente(agente="capacidades", ...)` para atualizar `CAPACIDADES_ATUAIS.md` e dar um resumo curto do que mudou.
- Em "Leitura e busca em arquivos": "`delegar_para_agente` continua existindo apenas para `capacidades` e `casa` — nunca para leitura, listagem ou busca de arquivo." Substituída pela regra de que leitura e busca são sempre feitas pela própria AILA.
- Em "Leitura e busca em arquivos": "chame de novo com o `inicio_linha` indicado até cobrir o que precisa, sem se preocupar em 'estourar' a resposta". Substituída pela descrição da leitura limitada por caracteres.
- Em "Criando arquivos e notas": "`criar_arquivo`/`criar_pasta` são de uso geral e qualquer agente futuro (ex: um agente desenvolvedor) usa as mesmas funções, nunca reimplementa criação de arquivo do zero."
- Seção "Localizando arquivos e conteúdo", "Criando arquivos e notas — mesma separação por domínio", "Quando é memória, não arquivo físico" e "Ferramentas de memória": quatro seções que repetiam a mesma separação por domínio; fundidas em "Memória e conhecimento" e "Domínio: cofre ou arquivo físico?".
- Em "Idioma": a entrada "pôr do sol" estava na lista de proibidos e ao mesmo tempo dita correta em PT-BR; removida da lista.
