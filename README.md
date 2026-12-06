<div align="center">

<img src="docs/assets/Banner.png" alt="AILA — assistente pessoal com voz, memória e ferramentas próprias" width="100%">

**Assistente pessoal com loop próprio, voz em tempo real e memória de longo prazo.**
Python 3.12 · FastAPI + WebSocket · MCP nativo · Windows

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-WebSocket-009688?logo=fastapi&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-nativo-6E56CF)
![Plataforma](https://img.shields.io/badge/plataforma-Windows-0078D4)
![Licença](https://img.shields.io/badge/licença-proprietária-lightgrey)

</div>

---

# O que é a AILA

# AILA — Assistente Inteligente Local Adaptativa

A AILA é um projeto de assistente pessoal inteligente, desenvolvido para funcionar na máquina do próprio usuário, com foco em autonomia, personalização e adaptação contínua.

Mais do que executar comandos, a proposta da AILA é construir uma assistente capaz de conhecer progressivamente seu usuário: compreender seus gostos, interesses, hábitos e preferências, aprender com as interações e utilizar esse conhecimento para oferecer uma experiência cada vez mais personalizada.

A visão do projeto é fazer com que a AILA vá além de uma assistente reativa. A ideia é que ela possa acompanhar os interesses do usuário, manter-se atenta a notícias, novidades e curiosidades relevantes, organizar informações importantes e, futuramente, antecipar necessidades com base no contexto e no histórico de interações.

## 🧠 Conceito e visão

A AILA está sendo desenvolvida em torno de alguns pilares fundamentais:

- Personalização e adaptação — aprender progressivamente os gostos, interesses e preferências do usuário.
- Memória e contexto — construir uma memória contínua das interações e informações relevantes do cotidiano.
- Autonomia agêntica — interpretar solicitações, planejar ações, utilizar ferramentas, analisar resultados e continuar trabalhando até atingir o objetivo.
- Conhecimento e atualidade — acompanhar assuntos, notícias e curiosidades alinhados aos interesses do usuário.
- Execução local — manter sua estrutura principal na máquina do usuário, priorizando autonomia e controle sobre os próprios dados.
- Interação natural — oferecer comunicação por texto e voz, aproximando a experiência de uma conversa com uma assistente pessoal.

## ⚙️ O que a AILA já faz hoje

Conversa com voz e presença
Fala por texto e por voz sintetizada, com estado vocal contínuo entre mensagens — se for madrugada, ela está sonolenta; se o assunto esquenta, ela acorda aos poucos. Mantém personalidade própria e memória de como fala, em vez de reiniciar a cada conversa.

Memória real, não contexto de sessão
Tudo que importa vira nota permanente num cofre Obsidian: pessoas, projetos, gastos, decisões, curiosidades. Ela consulta essa memória antes de responder e registra sozinha, sem esperar que o usuário peça. Uma conversa de hoje pode mudar a resposta de três semanas depois.

Autonomia agêntica com ferramentas reais
Um loop próprio interpreta o pedido, decide quais ferramentas usar, executa, avalia o resultado e continua até concluir — sem orquestrador externo. Tem acesso a arquivos do sistema, navegador real, GitHub, Gmail e agenda, busca na internet, leitura de PDF/Word/Excel e um grafo do próprio código-fonte para localizar funções e dependências.

Agentes especializados
Delega para subagentes com escopos distintos: um controla a casa via Home Assistant, um planeja a arquitetura antes de escrever código, um implementa o back-end, um implementa a interface, e um audita o trabalho de forma independente. É um time, não um prompt.

Economia de contexto por design
Um seletor dinâmico envia ao modelo apenas as ferramentas que aquele turno realmente precisa. Em vez de carregar dezenas de schemas em toda mensagem, carrega dois ou três — reduzindo custo e erro de escolha ao mesmo tempo.

Autorização em camadas
Nem tudo é liberado igual: leitura sempre livre, ação avulsa executa direto, projeto inteiro exige uma aprovação única que persiste até o fim, e comando destrutivo sempre pergunta antes. A proteção é comportamental, não um "sim" mecânico a cada passo.

## 🏗️ Arquitetura

O diferencial não está no prompt, e sim nas partes difíceis resolvidas: seleção dinâmica de ferramentas, memória persistente fora da janela de contexto, autorização com estado, agentes com escopo auditável e log por turno — cada mensagem deixa rastro de qual ferramenta rodou, com quais argumentos e com qual resultado.

Fluxo de uma mensagem:

```
entrada (texto ou voz)
→ montagem de contexto (personalidade + memória + histórico)
→ seleção dinâmica de ferramentas
→ loop agêntico (decidir → executar → avaliar → repetir)
→ resposta (texto + voz)
→ registro em memória e log
```

## 🎯 Objetivo

Construir uma assistente pessoal que não apenas responda ao que o usuário pergunta, mas que, com o tempo, seja capaz de compreender melhor quem ele é, o que importa para ele e como pode ajudá-lo no dia a dia.

A proposta da AILA é evoluir de uma assistente que executa comandos para uma inteligência pessoal que aprende, se adapta e acompanha seu usuário.

## Telas

<div align="center">

<img src="docs/assets/Inicial.png" alt="Tela inicial" width="85%"><br>
<sub><b>Tela inicial</b> — porta de entrada em <code>localhost:8000</code></sub>
<br>
<br>
<img src="docs/assets/chat-texto.png" alt="Chat por texto" width="85%"><br>
<sub><b>Chat por texto</b> — histórico e chamadas de ferramenta visíveis</sub>
<br>

<br>
<img src="docs/assets/chat-voz.png" alt="Chat por voz" width="85%"><br>
<sub><b>Chat por voz</b> — captura no navegador e resposta falada</sub>
<br>
<br>
<img src="docs/assets/terminal.png" alt="Terminal" width="85%"><br>
<sub><b>Terminal</b> — o mesmo loop agêntico, sem navegador</sub>
<br>

</div>

<br>

**Rotas de trabalho:**

<div align="center">

<img src="docs/assets/rota-briefing.png" alt="Rota de briefing" width="85%"><br>
<sub><b>Briefing</b> — o que a AILA precisa ter à mão</sub>
<br>
<br>
<img src="docs/assets/rota-projetos.png" alt="Rota de projetos" width="85%"><br>
<sub><b>Projetos</b> — seus projetos salvos</sub>

</div>

## Rotas do menu

A interface é uma página só, com rotas trocadas por botão no menu superior:

| Rota | O que abre |
|---|---|
| **AILA** | Espaço de conversa por voz. |
| **Briefing** | Informações importantes que a AILA precisa ter à mão. |
| **Memórias** | Resumo do que a AILA guardou. |
| **Projetos** | Projetos salvos. |
| **Casa** | Dispositivos da casa via Home Assistant. |

### Conversas isoladas

Na interface web, cada conversa é uma sessão independente: histórico, chamadas de ferramenta e contexto ficam isolados por conversa. Trocar de conversa não mistura assuntos, e o histórico completo de cada uma é gravado em `data/conversations.db` (SQLite), sem os limites de contexto do modelo. Na prática, dá para manter meses de conversas separadas — cada tema na sua própria conversa, sem que uma contamine a outra.

## Como o ciclo funciona

```
usuário (texto ou voz)
        │
        ▼
   core/agent.py ──► cliente LLM (multi-provedor)
        │                    │
        │◄── tool calls ─────┘
        ▼
  seletor de ferramentas ──► executa tool nativa / agente / MCP
        │                              │
        │◄──────── resultado ──────────┘
        ▼
   resposta final (texto + TTS)
```

- **Seletor de ferramentas** (`core/agent.py`): só envia ao LLM as ferramentas que o contexto pede, mantendo o prompt enxuto.
- **Autorização** (`core/`): ação avulsa pedida pelo usuário executa direto; projeto de múltiplas etapas passa por um plano aprovado (`aprovar_tarefa` → `finalizar_projeto_aprovado`).
- **Skills**: conhecimento carregado sob demanda, apenas quando o assunto aparece — não ocupa contexto em todo turno.

## Estrutura do repositório

```
aila-agente/
├── main.py                  # entrada do terminal
├── config.py                # configuração central
├── core/                    # loop, clientes LLM, autorização, parsing, áudio, TTS, UI, prompts
├── agents/                  # subagentes + registry + prompts
├── tools/                   # ferramentas nativas
├── api/                     # servidor FastAPI + frontend (chat/)
├── data/                    # banco de conversas (conversations.db)
├── audio/                   # captura e streaming de áudio
├── memory/                   # memória de curto/longo prazo e sincronização
├── services/                # serviços auxiliares
├── skills/                  # habilidades carregadas sob demanda (SKILL.md)
├── segundo_cerebro/         # cofre Obsidian (CONHECIMENTO-IA)
├── scripts/                 # utilitários de diagnóstico
├── docs/                    # documentação, planos e assets
├── sandbox/                 # área isolada para testes e rascunhos
├── bat/                     # iniciar, reiniciar, backup, reset
└── tests/                   # testes
```

## Ferramentas nativas

| Grupo | Ferramentas |
|---|---|
| **Arquivos** | `listar_pasta`, `ler_arquivo_sistema`, `buscar_em_arquivos`, `criar_arquivo`, `criar_pasta`, `editar_arquivo`, `apagar_item` |
| **Web** | `buscar_web` (SearXNG local), `ler_pagina_web`, `ler_documento` (PDF, Word, CSV, Excel) |
| **Agentes** | `delegar_para_agente`, `aprovar_tarefa`, `finalizar_projeto_aprovado` |
| **Sistema** | `obter_hora_data`, `sincronizar_memoria`, `desligar_monitores`, `ligar_monitores` |

## Subagentes

Cada subagente é um loop próprio, com prompt e permissões específicas. O fluxo de desenvolvimento é sequencial:

| Agente | Papel |
|---|---|
| `planejador` | Fecha arquitetura, arquivos e ordem de execução em `docs/planos/` antes de qualquer código. |
| `dev_back` | Valida o plano, grava o técnico e implementa o back-end por etapas, com testes. |
| `dev_front` | Implementa a tela (HTML/CSS/JS) depois do back-end das etapas que ela consome. |
| `revisor` | Auditoria independente: só lê e executa, devolve APROVADO ou REPROVADO. |
| `casa` | Home Assistant: aparelhos, temperatura, modos e ventilador. |
| `capacidades` | Varre tools, agentes, skills e MCPs reais e mantém o inventário atualizado. |

## Skills

Carregadas sob demanda, com o conteúdo em `skills/<nome>/SKILL.md`:

- **padroes-codigos** — convenções de qualidade (organização, docstrings, tratamento de erro, PEP 8).
- **uso-de-ferramentas** — armadilhas das ferramentas nativas: ler antes de alterar, agrupar chamadas independentes, edição literal.
- **ambiente-do-projeto** — `run_process`, seletor de ferramentas, logs, Windows e áudio.
- **obsidian-e-memoria** — nomes reais das ferramentas do MCP Obsidian e template de notas.
- **planilhas** — como montar .xlsx e .csv com `criar_planilha`: estrutura, fórmulas e validação reabrindo o arquivo.

## Integrações MCP

| MCP | Uso |
|---|---|
| **Obsidian** | Notas do cofre: ler, escrever, append, patch, mover, busca, tags, document map, nota periódica. |
| **Gmail** | E-mails e threads, labels, rascunhos, envio, lixeira, mais Google Calendar (eventos e próximos compromissos). |
| **GitHub** | Repositórios, arquivos, issues, pull requests, branches, commits e busca de código. |
| **Navegador (Playwright)** | Navegação real, cliques, formulários, screenshot, abas e execução de JS. |
| **Grafo do código (Graphify)** | `get_node`, `get_neighbors`, `shortest_path` sobre `graphify-out/`. |
| **Commands** | `run_process` — a única via de execução de comandos no processo principal. |

## Voz

O reconhecimento de fala usa **Nemotron local**. No terminal ele mostra parciais enquanto você fala; na interface web a gravação é enviada ao tocar em *concluir* e o navegador converte o áudio para WAV PCM mono de 16 kHz antes do envio. A resposta do agente e o TTS usam os serviços configurados no `.env` (TTS via `edge-tts`).

Para usar Nemotron no terminal:

```powershell
$env:AILA_AUDIO_INPUT_DEVICE = "23"   # índice WASAPI; confira se mudar de máquina
.\venv\Scripts\python.exe .\main.py
```

Sem `AILA_AUDIO_INPUT_DEVICE`, a AILA usa o microfone padrão do Windows. Para listar os índices atuais:

```powershell
.\venv\Scripts\python.exe -c "import sounddevice; print(sounddevice.query_devices())"
```

No terminal, digite `voz`, fale e pressione Enter para finalizar.

## Configuração (`.env`)

Toda a configuração vive em um único `.env` na raiz, lido por `config.py`. Comece copiando `.env.example`. Nada é obrigatório além do que o seu cenário realmente usa: um provedor de LLM, a pasta base e as integrações que você pretende ligar.

### Provedor de LLM

| Variável | Para que serve |
|---|---|
| `PROVEDOR_LLM` | Provedor usado pelo loop. Opções: `9router` (padrão), `groq`, `openrouter`, `deepseek`, `opencode`. |
| `CHAVE_API_9ROUTER` | Chave do 9router. |
| `CHAVE_API_GROQ` | Chave da Groq. |
| `CHAVE_API_OPENROUTER` | Chave do OpenRouter. |
| `CHAVE_API_DEEPSEEK` | Chave da DeepSeek. |
| `CHAVE_API_OPENCODE` | Chave do OpenCode. |
| `NOME_MODELO` | Modelo usado. Em OpenRouter e 9router o formato é `empresa/modelo`; nos demais, o nome simples do modelo. |

### Memória e contexto

| Variável | Para que serve |
|---|---|
| `BASE_FOLDER` | Raiz do projeto, usada pelas ferramentas de arquivo. |
| `MEMORY_PATH` | Caminho da base de memória. |
| `HIST_TOOL_MAX_CHARS` | Teto de caracteres que o resultado de uma ferramenta pode devolver para o histórico. |
| `CTX_MAX_MENSAGENS` | Quantas mensagens entram no contexto enviado ao modelo. |
| `CTX_RECENTES_INTEIRAS` | Quantas mensagens recentes entram inteiras, sem resumo. |
| `CTX_LIMITE_TEXTO` | Limite de texto por mensagem ao montar o contexto. |
| `CTX_LIMITE_TOTAL_CHARS` | Teto total de caracteres do contexto. |
| `CTX_TOOL_ATIVO_CHARS` | Tamanho reservado para o resultado da ferramenta da iteração atual. |
| `CTX_TOOL_ITERACAO_ANTERIOR_CHARS` | Tamanho reservado para resultados de iterações anteriores. |
| `CLASSIFICADOR_PROMPT_COMPACTO` | Liga o modo compacto do prompt do classificador de intenção. |
| `CLASSIFICADOR_MSGS` | Quantas mensagens o classificador enxerga. |
| `CLASSIFICADOR_CHARS_MSG` | Quantos caracteres por mensagem o classificador enxerga. |

### Voz e áudio

| Variável | Para que serve |
|---|---|
| `AILA_AUDIO_INPUT_DEVICE` | Índice do microfone de entrada. Vazio = padrão do sistema. |
| `VOZ_MAX_CHARS` | Teto de caracteres de uma resposta destinada à fala (padrão `450`). |
| `VOZ_SILENCIO_ENVIO_S` | Silêncio em segundos que fecha o turno de fala (padrão `3.0`). |
| `VOZ_SILENCIO_ADAPTATIVO` | `1` deixa o limiar de silêncio se ajustar ao ruído do ambiente. |
| `VOZ_SILENCIO_CURTO_S` | Janela curta usada na calibragem inicial do microfone. |

### Integrações

| Variável | Para que serve |
|---|---|
| `OBSIDIAN_MCP_URL` | URL do servidor MCP do Obsidian (cofre como memória de longo prazo). |
| `OBSIDIAN_MCP_TOKEN` | Token do MCP do Obsidian. |
| `OBSIDIAN_BUSCA_MAX_ARQUIVOS` | Quantos arquivos a busca no cofre abre por vez. |
| `OBSIDIAN_BUSCA_MAX_MATCHES_POR_ARQUIVO` | Quantas ocorrências por arquivo a busca devolve. |
| `OBSIDIAN_BUSCA_CONTEXTO_CHARS` | Caracteres de contexto ao redor de cada ocorrência. |
| `OBSIDIAN_BUSCA_MAX_CHARS` | Teto de caracteres da resposta da busca. |
| `HA_URL` | Endereço do Home Assistant. |
| `HA_TOKEN` | Token de longa duração do Home Assistant. |
| `GITHUB_TOKEN` | Token para as ferramentas do GitHub. |
| `AILA_API_TOKEN` | Token que protege a API quando ela é exposta fora de `localhost`. |

### Logs

| Variável | Para que serve |
|---|---|
| `AILA_LOG_NIVEL` | Nível mínimo registrado (`DEBUG`, `INFO`, `WARNING`, ...). |
| `AILA_LOG_CONSOLE` | `1` mostra o log também no console. |
| `AILA_LOG_DIR` | Pasta dos arquivos de log. |
| `AILA_LOG_MAX_MB` | Tamanho máximo de cada arquivo antes do rodízio. |
| `AILA_LOG_BACKUPS` | Quantos arquivos antigos são mantidos. |

### Exemplo mínimo

```dotenv
PROVEDOR_LLM=groq
CHAVE_API_GROQ=sua-chave-aqui
NOME_MODELO=nome-do-modelo
BASE_FOLDER=C:\Users\Black\Documents\aila-agente
MEMORY_PATH=memory
```

O resto pode ficar de fora: os valores padrão do `config.py` assumem um uso local, com a maior parte das integrações desligada até você preencher as chaves.

## Instalação

Pré-requisitos: **Python 3.12**, Windows (o áudio usa `sounddevice`/WASAPI), e um `.env` baseado em `.env.example`.

```powershell
python -m venv venv
.\venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

Dependências principais: `groq`, `openai`, `fastapi`/`uvicorn` (instalados via `uv`), `sherpa-onnx` + Nemotron para ASR local, `edge-tts` para TTS, `sounddevice` e `soundfile` para áudio, `mcp` para as integrações e `httpx` para chamadas HTTP.

## Rodando

**Terminal:**

```powershell
.\bat\iniciar_aila.bat
```

**Interface web em desenvolvimento** (com recarga automática):

```powershell
.\bat\iniciar_aila_interface.bat
```

Esse modo ignora `tools/mcp_bridge.py` no reload: a própria AILA pode editar esse arquivo, e recarregá-lo interromperia conexões MCP e respostas de voz em andamento.

**Interface web estável** (sem recarga, recomendada durante conversas por voz):

```powershell
.\bat\iniciar_aila_interface_estavel.bat
```

Nesse modo, alterações de código só entram em vigor após reiniciar o servidor.

**Direto pela raiz:**

```powershell
# desenvolvimento
.\venv\Scripts\python.exe -X utf8 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload --reload-exclude tools/mcp_bridge.py --ws-ping-interval 20 --ws-ping-timeout 120

# estabilidade
.\venv\Scripts\python.exe -X utf8 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --ws-ping-interval 20 --ws-ping-timeout 120
```

Depois abra `http://localhost:8000`.

## Scripts auxiliares (`bat/`)

| Script | Função |
|---|---|
| `iniciar_aila.bat` | Sobe a AILA no terminal. |
| `iniciar_aila_interface.bat` | Interface web com recarga automática. |
| `iniciar_aila_interface_estavel.bat` | Interface web sem recarga. |
| `reiniciar_aila.bat` / `reiniciar_aila_terminal.bat` | Reinício limpo. |
| `backup_segundo_cerebro.bat` | Backup do cofre para `backups_config/`. |
| `reset_total_aila.bat` | Reset completo (destrutivo). |

## Memória e conhecimento

Notas vivem em `segundo_cerebro/CONHECIMENTO-IA`. Pessoas, projetos, curiosidades e registros de conversa são criados e atualizados via MCP do Obsidian, seguindo o template de cada tipo. A pasta `memory/` guarda o histórico operacional de curto e longo prazo, e `sincronizar_memoria` varre a raiz do projeto para manter o inventário atualizado. Já `data/conversations.db` guarda cada conversa da interface web como sessão isolada, com as mensagens completas e sem corte de contexto.

## Solução de problemas

| Sintoma | O que verificar |
|---|---|
| `http://localhost:8000` não abre | Se o servidor subiu sem erro e se a porta 8000 não está ocupada por outro processo. |
| A voz não é captada | `AILA_AUDIO_INPUT_DEVICE` apontando para o índice certo do microfone (use `--list-devices`). |
| A resposta falada corta no meio | Na interface em desenvolvimento, o recarregamento derruba o WebSocket; use a versão estável durante conversas. |
| Uma ferramenta do MCP não aparece | O seletor só envia a tool que algum bloco de prompt pede. Confira o bloco e reinicie o servidor. |
| Nada é encontrado no cofre | Confira `OBSIDIAN_MCP_URL` e `OBSIDIAN_MCP_TOKEN` e se o servidor MCP do Obsidian está no ar. |
| Muitos tokens gastos por turno | Ajuste `CTX_*`, `CLASSIFICADOR_*` e `HIST_TOOL_MAX_CHARS`: contexto grande é o maior custo. |

## Licença

Copyright (c) 2026 Luan De Almeida Lemos. Todos os direitos reservados — veja `LICENSE`.
