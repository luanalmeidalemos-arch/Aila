# AILA Agent — Corpo da AILA

Assistente pessoal com loop próprio, LLMs e tools de memória, arquivos, automação, casa e voz. Conhecimento de longo prazo em `segundo_cerebro/`.

## Módulos
- **core/** — loop principal, clientes LLM, autorização, parsing, histórico, áudio, TTS, UI e prompts do sistema.
- **agents/** — agentes especializados + registry + prompts.
- **tools/** — ferramentas nativas.
- **api/** — interface web (FastAPI) + frontend `chat/`.
- **audio/** — captura e processamento de áudio/voz.
- **memory/** — memória de curto/longo prazo e sincronização.
- **services/** — serviços auxiliares.
- **skills/** — habilidades carregadas sob demanda (`SKILL.md`): `padroes-codigos`, `uso-de-ferramentas`, `ambiente-do-projeto`, `obsidian-e-memoria`.
- **segundo_cerebro/** — vault de notas/conhecimento.
- **docs/** — documentação adicional; **sandbox/** — área isolada para testes; **util/** — utilitários; **tests/** — testes; **backups_config/** + `backup_segundo_cerebro.bat` — backups.
- **main.py** — ponto de entrada; **config.py** — configuração; `requirements.txt`, `docker-compose.yml`, `.env`/`.env.example`; scripts `.bat` (iniciar/reiniciar/reset).
- **Raiz (arquivos adicionais)** — `INTERFACE_README.md`, `inicializacao.md`, `iniciar_aila_interface.bat`, `reiniciar_aila_terminal.bat`, `.playwright-mcp`, `.gitignore`; pastas `cache/` e `logs/` (dados/execução). Internos/não-documentação: `venv/`, `__pycache__/`, `.vscode/`.

## Tools nativas (tools/)
- **memory_tools** — memória de curto/longo prazo.
- **system_tools** — acesso a sistema, arquivos e processos.
- **casa_tools** — automação e controle da casa.
- **documentos_tools** — manipulação de documentos.
- **execucao_tools** — execução de comandos/ações.
- **aprovacao_tools** — fluxo de autorização/aprovação.
- **capacidades_tools** — consulta das próprias capacidades.
- **self_edit_tools** — autoedições de código/config.
- **skills_tools** — carregamento e uso de skills.
- **sync_tools / sync_memoria** — sincronização de memória.
- **hora_data** — hora e data.
- **mcp_bridge** — ponte para ferramentas MCP externas.
- **registry** — registro/descoberta de tools.

## Agentes especializados (agents/)
- **casa** (casa_agent.py) — automação residencial.
- **capacidades** (capacidades_agent.py) — mapeia e mantém o que a AILA sabe fazer.
- **planejador** — fecha arquitetura, arquivos e ordem de execução antes de codar (planos em `docs/planos/`).
- **revisor** — auditoria independente de código; só lê e executa, devolve APROVADO ou REPROVADO.
- **dev_back** — implementa o back-end de um plano fechado, por etapas, com testes.
- **dev_front** — implementa a tela (HTML/CSS/JS) de um plano fechado, após o back-end concluído.
- Prompts adicionais em `agents/prompts/`: pesquisador, planilhas, desenvolvedor_fullstack.

## Skills
- **padroes-codigos** — convenções de qualidade de código (organização, docstrings, tratamento de erro, PEP 8).
- **uso-de-ferramentas** — armadilhas e padrões das tools nativas (ler antes de alterar, agrupar chamadas independentes).
- **ambiente-do-projeto** — regras do ambiente: `run_process`, seletor de tools, logs, Windows e áudio.
- **obsidian-e-memoria** — nomes reais das tools do MCP Obsidian e template de notas de Pessoas.

## MCPs ativos
- **GitHub** — repositórios, arquivos (create/update/push/get), issues, pull requests, branches, commits, forks e buscas de código/usuários.
- **Gmail** — busca/leitura de e-mails, labels, rascunho, envio, lixeira e agenda (Google Calendar: listar e próximos eventos).
- **Obsidian** — leitura/escrita de notas do vault, busca, tags, document map e nota periódica.
- **Navegador (Playwright)** — navegação, cliques, formulários, screenshot, abas e execução de JS.
- **Grafo do código (Graphify)** — `get_node`, `get_neighbors` e `shortest_path` sobre `graphify-out/`.
- **Commands** — `run_process`, única via de execução de comandos no processo principal.

## Transcricao de voz

O reconhecimento de voz usa o Nemotron local no terminal e na interface web. A resposta do agente continua usando o provedor LLM configurado; Groq permanece disponivel como LLM se estiver selecionado.

No terminal, Nemotron mostra parciais durante a captura. Na interface web, a gravacao continua sendo enviada depois que o usuario toca em concluir; o navegador converte o audio para WAV PCM mono de 16 kHz antes do envio.

Para usar Nemotron no terminal:

```powershell
$env:AILA_AUDIO_INPUT_DEVICE = "23"  # indice WASAPI atual deste PC; confira se mudar
.\venv\Scripts\python.exe .\main.py
```

Para usar o modo de voz da interface web em desenvolvimento, inicie o servidor:

```powershell
.\iniciar_aila_interface.bat
```

Esse modo mantém a recarga automática, mas ignora `tools/mcp_bridge.py`: a AILA pode
editar esse arquivo por meio de `editar_arquivo`, e recarregá-lo interromperia
conexões MCP e respostas de voz em andamento.

Para priorizar estabilidade durante conversas por voz, use o modo sem recarga:

```powershell
.\iniciar_aila_interface_estavel.bat
```

Nesse modo, alterações de código só entram em vigor após reiniciar o servidor.

Para iniciar diretamente da raiz do projeto, em desenvolvimento:

```powershell
.\venv\Scripts\python.exe -X utf8 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload --reload-exclude tools/mcp_bridge.py --ws-ping-interval 20 --ws-ping-timeout 120
```

Ou, para estabilidade, sem `--reload`:

```powershell
.\venv\Scripts\python.exe -X utf8 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --ws-ping-interval 20 --ws-ping-timeout 120
```

Abra `http://localhost:8000`, use o modo de voz e toque em concluir para enviar a gravacao. O navegador converte o arquivo localmente; a transcricao Nemotron so comeca depois do envio, portanto a interface web ainda nao exibe parciais ao vivo. A resposta do agente e o TTS continuam usando os servicos ja configurados.

No terminal da AILA, digite `voz`, fale e pressione Enter para finalizar. Para listar os indices atuais, execute `.\venv\Scripts\python.exe .\scripts\test_nemotron_live.py --list-devices`. Sem `AILA_AUDIO_INPUT_DEVICE`, a AILA usa o microfone padrao do Windows.
