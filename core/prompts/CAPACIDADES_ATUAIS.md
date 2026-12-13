# CAPACIDADES ATUAIS DA AILA
Varredura de 04/11/2026, atualizada em 13/12/2026 (avisos agendados, provedor NVIDIA NIM, áudio no chat, agentes, busca, documentos).
Não existe capacidade fora desta lista. Não invente tool, agente ou MCP que não esteja aqui.

## Inventário de ferramentas
- Nativas: listar_pasta, ler_arquivo_sistema, buscar_em_arquivos, criar_arquivo, criar_pasta, editar_arquivo, apagar_item, aprovar_tarefa, finalizar_projeto_aprovado, delegar_para_agente, obter_hora_data, sincronizar_memoria, buscar_web, ler_pagina_web, ler_documento, desligar_monitores, ligar_monitores, agendar_rotina, listar_rotinas, cancelar_rotina, pausar_rotina, adiar_aviso, confirmar_aviso.
- Obsidian (MCP, `mcp_obsidian_`): listar, ler, escrever, append, patch, apagar e mover notas, document map, arquivo ativo, nota periódica, busca (query/simple), tags, comandos, abrir arquivo.
- Gmail (MCP, `mcp_gmail_`): busca e leitura de e-mails e threads, labels, rascunho, envio, lixeira, marcar lido/não lido, agenda (listar_eventos, proximos_eventos).
- GitHub (MCP, `mcp_github_`): repositórios (buscar, criar, fork, branch), arquivos (ler, criar/atualizar, push_files), busca de código/issues/usuários, issues (criar, listar, atualizar, comentar), PRs (criar, listar, ler, merge, review, arquivos, status, comentários), commits.
- Navegador (MCP, `mcp_navegador_`): navegar/voltar, snapshot, clicar, digitar, hover, drag, select, preencher formulário, screenshot, console e network, abas, upload, find na página, executar JS.
- Grafo do código (MCP, `mcp_grafo_`, Graphify): `get_node` (onde algo é definido), `get_neighbors` (quem chama e o que chama, com arquivo:linha) e `shortest_path` (caminho entre duas funções). O grafo fica em graphify-out/ e é atualizado com `graphify update .`; as linhas podem ficar defasadas depois de editar código.
- Commands (MCP): `run_process`, a única via de rodar comando na AILA principal.

## Interface web: conversas isoladas
- Cada conversa é uma sessão independente (histórico, tools chamadas e contexto separados), gravada em data/conversations.db (SQLite, via memory/conversations.py): dá para trocar de assunto sem misturar e manter meses de conversas separadas por tema.

## Avisos agendados (rotinas)
- Tools (`tools/rotinas_tools.py`): `agendar_rotina(motivo, proximo, intervalo_horas, intervalo_minutos, ate, confirmacao, reaviso_minutos, max_reavisos)`, `listar_rotinas`, `cancelar_rotina`, `pausar_rotina`, `adiar_aviso(rotina, minutos)`, `confirmar_aviso(rotina)`. A LLM só preenche parâmetros; quem calcula horários é `core/agendador.py`.
- Motor: `core/avisos.py` (registro), `core/agendador.py` (dispara sozinho, em voz alta, sem depender de mensagem nova), `core/escuta.py` (escuta a resposta para confirmar o aviso), `api/avisos_rotas.py` e `api/chat/avisos.js` (ponte com a interface web).
- Estado local das rotinas fica em arquivo fora do git.

## Modelos (LLM)
- `core/llm_client.py`: provedores OpenAI e NVIDIA NIM (nemotron), escolhidos por `config.py` e `.env`.

## Busca em arquivos e documentos
- `buscar_em_arquivos(termo, pasta, extensoes, regex, buscar_em, max_resultados, contexto)`: procura texto (ou nome de arquivo) no projeto e devolve `arquivo:linha: trecho`; `contexto` de 0 a 5 mostra as linhas ao redor. Ignora venv, sandbox, logs, memory, segundo_cerebro e arquivos de credenciais. Não usar no cofre do Obsidian.
- `ler_documento`: lê PDF, Word, CSV e Excel.
- Relações entre funções (quem chama X, o que depende de X): usar o grafo. Achar texto, frase ou nome: usar `buscar_em_arquivos`.

## Web
- `buscar_web(consulta, quantidade=8 (máx 15), idioma="pt-BR")`: SearXNG local (localhost:8888).
- `ler_pagina_web(url, max_caracteres=6000, inicio=0)`: página cortada em blocos; usar `inicio` para continuar (máx 20000).

## Comandos e busca de texto
- Busca de texto em arquivos locais: `buscar_em_arquivos`. `mcp_commands_run_process` com grep/rg só se realmente necessário (pode devolver só o exit code; ver a skill `ambiente-do-projeto`).
- Outras buscas: `mcp_obsidian_search_simple` e `_search_query` (cofre), `mcp_github_search_code` (GitHub) e `mcp_navegador_browser_find` (texto na página aberta, não em arquivos).

## Monitores (tools/monitor_tools.py)
- `desligar_monitores`: standby (SC_MONITORPOWER=2); o PC e a AILA continuam rodando, some só a imagem.
- `ligar_monitores`: acorda o monitor com movimento sintético de cursor; volta em até 2s. NÃO liga monitor desligado no botão físico (exigiria DDC/CI).
- Não pedem confirmação (reversíveis com mouse ou teclado).

## Agentes (agents/registry.py, via `delegar_para_agente`) — liberados
- `casa` — controla aparelhos do Home Assistant (listar_dispositivos_casa, controlar_dispositivo_casa: ligar/desligar, temperatura, modo, ventilador).
- `capacidades` — mantém ESTE arquivo atualizado (varre tools, agentes, skills e MCPs reais).
- `planejador` — fecha arquitetura/arquivos/ordem em docs/planos/<slug>.md ANTES de codar; só aprova plano fechado.
- `revisor` — auditoria independente: só lê e executa (`executar_comando`); devolve APROVADO ou REPROVADO com problemas específicos.
- `dev_back` — back-end de um plano fechado: valida o plano, grava `tecnico_back.md` e só depois implementa por etapa, com testes.
- `dev_front` — tela (HTML/CSS/JS) de um plano fechado, depois que o back-end das etapas que ela consome está CONCLUÍDO: grava `tecnico_front.md` e implementa em static/.
- Quando delegar: ver a seção "Agentes" do `regras.md`.

## Skills (carregadas sob demanda, skills/<nome>/SKILL.md)
- `padroes-codigos` (SKILL.md: name=padroes-codigo) — convenções de qualidade de código (organização, docstrings, erro, PEP 8). Usar ao escrever/alterar código.
- `uso-de-ferramentas` — armadilhas e padrões das tools nativas (ler antes de alterar, agrupar chamadas independentes, editar_arquivo literal). Usar antes de sequências de 2+ calls.
- `ambiente-do-projeto` — regras do ambiente da AILA: run_process, seletor de tools e tool nova, log no console, Windows e áudio do Android. Abrir antes de rodar comando, mexer no seletor ou quando o Sr Luan reclamar de transcrição.
- `obsidian-e-memoria` — nomes reais das tools do MCP Obsidian e template de notas de Pessoas. Abrir antes de criar ou atualizar nota do cofre.
- `planilhas` — como montar .xlsx/.csv com `criar_planilha` (estrutura, fórmulas, validação reabrindo o arquivo). Abrir quando o pedido for criar planilha ou tabela.

## Existe no disco mas NÃO está disponível para a AILA principal
- `executar_comando` (terminal): só dentro dos agentes dev_back, dev_front e revisor.
- `listar_mcps_ativos` (tools/capacidades_tools.py): usado só pelo agente `capacidades`.
