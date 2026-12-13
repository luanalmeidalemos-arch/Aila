Status: PRONTO PARA APROVAÇÃO
# WhatsApp na AILA (Evolution API, chip dedicado 21 95956-7954)

## Objetivo
Fazer o Sr Luan — e a Alice, com identidade própria — conversar com a AILA pelo WhatsApp, por um chip dedicado
pareado por QR code, com o mesmo cérebro, as mesmas tools e a mesma memória do Obsidian do
chat web. Tudo gratuito, no Docker que o projeto já tem, subindo sozinho no logon do
Windows e sem janela visível.

## Fora do escopo
- API oficial da Meta (Cloud API) e qualquer serviço pago de WhatsApp.
- Número pessoal do Sr Luan: não é pareado (só o chip dedicado 21 95956-7954 é), mas ele
  conversa normalmente daqui.
- **Chamada de voz e de vídeo: a AILA não atende, não faz e não vai fazer.** No WhatsApp ela
  apenas troca mensagens de texto (e áudio na fase 2). Não existe ligação em nenhuma fase.
- Grupos, listas de transmissão e status: sempre ignorados (sem resposta).
- AILA iniciar conversa sozinha no WhatsApp (avisos/rotinas ficam no canal atual).
- Não há tela nova na AILA (o QR code é lido no painel da própria Evolution API).
- Transcrição por Groq: descartada (ver `contexto/audio_whatsapp.md`).
- Etapas 5 e 6 (áudio) só depois de as etapas 1–4 estarem funcionando.

## Decisões travadas
- Chip dedicado do bot: **21 95956-7954** (pareado por QR; não é o número pessoal dele).
- Whitelist: só **Sr Luan** e **Alice (esposa) — 22 99258-8838**. Qualquer outro número é
  ignorado e não recebe resposta. Grupos sempre ignorados.
- Números autorizados em `WHATSAPP_NUMEROS_AUTORIZADOS` (definidos em 13/12/2026): Sr Luan **21 99465-0214**
  (`5521994650214`) e Alice **22 99258-8838** (`5522992588838`), num `.env` que não vai para o
  repositório.
- **Cada pessoa tem o seu próprio espaço:** uma conversa por número no `conversations.db`
  (modality `whatsapp`, chave = JID do remetente), com histórico separado — o que Alice fala com
  a AILA não se mistura com a conversa do Sr Luan nem com o chat web. A memória do Obsidian é
  uma só para todos.
- **Identidade na entrada:** o número de origem define quem está falando. Alice é tratada como
  **Sr Alice** (nunca "Sr Luan", nunca um "você" genérico); o Sr Luan mantém o tratamento normal.
- Capacidades no WhatsApp = as mesmas do chat web (tools, Obsidian, busca web/SearXNG,
  agentes), com as exceções de voz/vídeo acima.
- Áudio (fase 2): transcrição **local** com `sherpa-onnx` + Nemotron via `api/voice.py`, WAV
  mono 16 kHz; ogg/opus do WhatsApp convertido com **ffmpeg** antes.
- **`CHAVE_API_GROQ` é provedor de LLM de texto, não de transcrição** — não usar para áudio.
- Execução sem janela: sobe no logon do Windows em background; o Sr Luan acompanha pelo
  celular. Hoje a AILA **não** sobe sozinha (ver `contexto/logon_windows.md`).
- Risco de bloqueio do número **aceito explicitamente** pelo Sr Luan, com chip dedicado; as
  boas práticas continuam: sem spam, sem envio em massa, delay humano entre envios.
- Projeto existente impõe: Python + FastAPI em `api/` com UMA instância da AILA em
  `_GLOBALS["AILA_GLOBAL"]`; `docker-compose.yml` na raiz (`searxng`, `gmail-mcp`);
  histórico em `data/conversations.db` via `ConversationStore` (modality).
- Um único processo AILA: a ponte do WhatsApp entra como rota do servidor atual (porta 8000),
  não como serviço separado. Conversa própria com modality `whatsapp`.

## Onde desenvolver
Projeto EXISTENTE: `C:\Users\Black\Documents\aila-agente` (Windows, PowerShell).
Criar: `docker\evolution\` (estado/volume da Evolution e do banco dela),
`services\whatsapp\` (cliente HTTP da Evolution, normalização de eventos, whitelist/dedup,
`audio.py` na fase 2), `api\whatsapp_rotas.py`, `data\whatsapp\` (mídia temporária, fase 2),
`bat\aila_oculta.vbs` + `bat\instalar_logon.ps1`, testes em `tests\`.
Alterar: `docker-compose.yml`, `config.py`, `.env.example`, `api\main.py` (registrar o router),
`README.md` e `inicializacao.md` (subir, reiniciar, preencher número, aviso do Groq).
Não tocar: `api\router.py`, `core\agent.py` e `memory\` além do necessário para apontar a
sessão do WhatsApp; `services\gmail-mcp\` e `docker\searxng\` ficam intactos.

## Variáveis de ambiente novas (documentar em `.env.example`)
- `WHATSAPP_ATIVO` (`1` liga as rotas do WhatsApp; `0` desliga sem remover código).
- `WHATSAPP_EVOLUTION_URL` (ex.: `http://localhost:8081`, porta confirmada na etapa 1).
- `WHATSAPP_EVOLUTION_APIKEY` (apikey global da Evolution).
- `WHATSAPP_EVOLUTION_INSTANCIA` (nome fixo da instância, ex.: `aila`).
- `WHATSAPP_WEBHOOK_TOKEN` (segredo que a Evolution manda no webhook; chamada sem ele = 401).
- `WHATSAPP_NUMEROS_AUTORIZADOS` (`5521994650214,5522992588838` — Sr Luan e Alice, separados
  por vírgula; é a única fonte da whitelist, sem número fixo no código).
- `WHATSAPP_NUMERO_BOT` (`5521959567954`, usado para descartar eco da própria conta).
- Fase 2: `WHATSAPP_AUDIO_ATIVO`, `FFMPEG_CAMINHO` (opcional; padrão é o `ffmpeg` do PATH).

## O que ler
| Caminho completo | Para que serve | Etapas |
|---|---|---|
| C:\Users\Black\Documents\aila-agente\docker-compose.yml | padrões de serviço: `container_name: aila-*`, volume `./docker/...`, `restart: unless-stopped`, porta local, log limitado | 1, 4 |
| C:\Users\Black\Documents\aila-agente\docs\planos\whatsapp-integracao\contexto\ambiente_aila.md | trechos verificados do projeto (compose, api/main.py, conversations.db, config.py, bat/) | 2, 3, 4 |
| C:\Users\Black\Documents\aila-agente\docs\planos\whatsapp-integracao\contexto\evolution_api.md | o que o Sr Luan pediu e o que falta confirmar na documentação da Evolution | 1, 2, 3, 5, 6 |
| C:\Users\Black\Documents\aila-agente\docs\planos\whatsapp-integracao\contexto\whatsapp_config.md | chip do bot, whitelist, capacidades, exceções de voz/vídeo, aceite do risco | 1, 2, 3 |
| C:\Users\Black\Documents\aila-agente\docs\planos\whatsapp-integracao\contexto\audio_whatsapp.md | regra do áudio: local, Nemotron, ffmpeg, nunca Groq | 5, 6 |
| C:\Users\Black\Documents\aila-agente\docs\planos\whatsapp-integracao\contexto\logon_windows.md | o que existe hoje de inicialização e por que não sobe sozinha | 4 |
| C:\Users\Black\Documents\aila-agente\api\main.py | onde a AILA é criada (`Agent(modo="api")`), como routers são registrados, `AILA_API_TOKEN` | 2, 3 |
| C:\Users\Black\Documents\aila-agente\api\avisos_rotas.py | exemplo de router registrado e de checagem de token/segredo | 2 |
| C:\Users\Black\Documents\aila-agente\api\router.py | como o chat web aciona a AILA gravando por conversa (referência, não alterar) | 3 |
| C:\Users\Black\Documents\aila-agente\memory\conversations.py | `ConversationStore`, `create_conversation(modality=...)`, `get_messages`, `save_messages` | 3 |
| C:\Users\Black\Documents\aila-agente\memory\history.py | `History(conversation_id=..., store=...)` — amarrar a conversa do WhatsApp | 3 |
| C:\Users\Black\Documents\aila-agente\core\agent.py | `_selecionar_tools` (~372) e `step`/`stream_step` (~1055/~1288) | 3 |
| C:\Users\Black\Documents\aila-agente\config.py | padrão de variável de ambiente (ElevenLabs, Groq, `AILA_API_TOKEN`) | 2, 4 |
| C:\Users\Black\Documents\aila-agente\.env.example | onde documentar as variáveis novas | 2 |
| C:\Users\Black\Documents\aila-agente\api\voice.py | `_transcrever_wav_nemotron` (27), `transcrever_audio` (63), `gerar_audio_resposta` (75) | 5, 6 |
| C:\Users\Black\Documents\aila-agente\requirements.txt | `sherpa-onnx==1.13.8` já instalado | 5 |
| C:\Users\Black\Documents\aila-agente\bat\iniciar_aila.bat | script atual de subida (base do script sem janela) | 4 |
| C:\Users\Black\Documents\aila-agente\bat\iniciar_aila_interface_estavel.bat | linha exata que sobe o servidor na porta 8000 | 4 |
| C:\Users\Black\Documents\aila-agente\inicializacao.md | como a AILA é levantada hoje no Windows | 4 |

## Etapas (em ordem)
Em qualquer etapa: se algo de "Leia" não existir ou faltar informação, o desenvolvedor PARA
e reporta o que falta, sem busca ampla.

### Etapa 1 — Subir a Evolution API e parear o chip 21 95956-7954
- Dono: geral
- Entregar: serviços novos no `docker-compose.yml` (Evolution API + banco dela) no padrão dos
  outros (`aila-*`, volume em `docker/evolution/`, porta local, log limitado), instância de
  nome fixo e pareamento por QR code lido no celular do chip dedicado, com a sessão salva em
  volume. Webhook ainda não aponta para a AILA.
- Pronto quando: com o compose levantado, o painel da Evolution abre no navegador, a instância
  aparece conectada com o número 21 95956-7954 e uma mensagem enviada do celular do Sr Luan
  para o chip dedicado aparece nos registros da Evolution como recebida.
- Leia: `docker-compose.yml`; `contexto/evolution_api.md`; `contexto/whatsapp_config.md`
  (seções 1 e 2); `contexto/ambiente_aila.md` (seção 1). Confirmar na documentação oficial a
  imagem/tag, as portas, o banco obrigatório e o formato do identificador do remetente no
  evento; registrar o que confirmou em `contexto/evolution_api.md`.
- Depende de: nada

### Etapa 2 — Receber no servidor da AILA com whitelist e segredo
- Dono: backend
- Entregar: rota nova no servidor atual que recebe o evento da Evolution e aceita apenas
  mensagem de texto em conversa individual de número autorizado (Sr Luan `5521994650214` e
  Alice `5522992588838`, via `WHATSAPP_NUMEROS_AUTORIZADOS`); ignora grupo, status, eco da
  própria conta e número fora
  da lista, sem responder a nenhum deles. Log de cada recebimento e de cada descarte com o
  motivo. Ainda não responde nada. Segredo compartilhado na chamada do webhook e variáveis
  novas no `config.py` e no `.env.example`; se `WHATSAPP_NUMEROS_AUTORIZADOS` estiver
  incompleta, o log avisa qual dos dois números autorizados está faltando.
- Pronto quando: mensagem do número do Sr Luan e mensagem de Alice aparecem no log com o texto
  recebido; mensagem de outro número aparece como ignorada com motivo; mensagem de grupo não
  aparece como recebida; chamada ao webhook sem o segredo é rejeitada.
- Leia: `api/main.py`; `api/avisos_rotas.py`; `config.py`; `.env.example`;
  `contexto/whatsapp_config.md`; `contexto/evolution_api.md` (formato do evento e webhook);
  `contexto/ambiente_aila.md` (seção 2).
- Depende de: etapa 1

### Etapa 3 — AILA responde no WhatsApp com o mesmo cérebro e memória
- Dono: backend
- Entregar: mensagem autorizada vira turno da AILA numa conversa própria com modality
  `whatsapp` no `conversations.db`, **uma por pessoa** (chave = JID do remetente), isolada do
  chat web e das outras pessoas; quem escreve define a identidade (Alice = "Sr Alice"); a resposta
  volta para o mesmo número,
  com marcação de "digitando" durante o processamento. As capacidades são as do chat web
  (tools, Obsidian, busca web, agentes) — a AILA apenas troca mensagens de texto: não atende
  chamada de voz/vídeo e não faz ligação. Falha de envio e tempo esgotado ficam no log; a AILA
  nunca responde a própria mensagem nem entra em laço.
- Pronto quando: o Sr Luan escreve no WhatsApp e recebe a resposta em texto ali, com uma tool
  e a memória do Obsidian funcionando; ao abrir a interface web, a conversa do WhatsApp
  aparece separada das outras e o que foi dito em um lado não vaza para o outro; a Alice
  escrevendo de outro celular abre uma conversa própria, tratada como "Sr Alice", sem histórico
  nem contexto do Sr Luan.
- Leia: `api/router.py`; `memory/conversations.py`; `memory/history.py`; `core/agent.py`;
  `api/main.py`; `contexto/ambiente_aila.md` (seções 2 e 3); `contexto/whatsapp_config.md`
  (seção 4).
- Depende de: etapa 2

### Etapa 4 — Subir sozinha no logon do Windows, sem janela
- Dono: geral
- Entregar: início automático no logon (Tarefa Agendada do Windows ou pasta Startup) rodando o
  servidor da AILA em background, sem janela visível, com log em arquivo; o compose já sobe
  sozinho pelo `restart: unless-stopped` quando o Docker Desktop inicia. Instrução curta em
  `inicializacao.md`/`README.md`: como ligar, como desligar, o que conferir quando não responde.
- Pronto quando: o Sr Luan reinicia o computador, não abre nada, manda mensagem do celular e
  recebe resposta da AILA no WhatsApp, sem nenhuma janela aberta na tela.
- Leia: `contexto/logon_windows.md`; `bat/iniciar_aila.bat`;
  `bat/iniciar_aila_interface_estavel.bat`; `inicializacao.md`; `docker-compose.yml`;
  `contexto/ambiente_aila.md` (seção 4).
- Depende de: etapa 3

### Etapa 5 — Fase 2: nota de voz vira texto (transcrição local)
- Dono: backend
- Entregar: nota de voz recebida é baixada da Evolution, convertida com ffmpeg para WAV mono
  16 kHz e transcrita **localmente** por `api/voice.py` (Nemotron); a transcrição entra na
  conversa do WhatsApp como mensagem do Sr Luan. Nenhuma chamada à Groq é feita para áudio. Se
  a transcrição falhar ou vier vazia, a AILA pede que ele escreva em texto. Mídia temporária em
  `data/whatsapp/`, apagada depois de processada.
- Pronto quando: o Sr Luan manda um áudio e a AILA responde em texto ao que ele falou, com a
  transcrição aparecendo no log e no histórico gravado; um áudio mudo ou corrompido gera o
  pedido para escrever em texto, sem travar a conversa.
- Leia: `contexto/audio_whatsapp.md`; `api/voice.py`; `requirements.txt`; `config.py`;
  `contexto/evolution_api.md` (como a mídia chega e como baixá-la).
- Depende de: etapa 3

### Etapa 6 — Fase 2: AILA responde também em áudio
- Dono: backend
- Entregar: quando a mensagem recebida foi áudio, a resposta vai como texto e também como nota
  de voz gerada pela ElevenLabs (`gerar_audio_resposta`) no formato que o WhatsApp aceita; se a
  geração falhar, o texto já enviado continua valendo e o erro fica no log.
- Pronto quando: mandando um áudio, chegam texto e um áudio com a mesma resposta, na voz de
  sempre da AILA, e o texto enviado corresponde ao áudio.
- Leia: `api/voice.py`; `config.py` (chaves ElevenLabs); `contexto/audio_whatsapp.md`;
  `contexto/evolution_api.md` (envio de mídia).
- Depende de: etapa 5

## Riscos
- WhatsApp não oficial viola os termos do WhatsApp e pode banir o número: risco **aceito pelo
  Sr Luan**, com chip dedicado, sem spam, sem envio em massa e delay humano entre envios.
- O computador precisa estar ligado, com Docker Desktop e a AILA rodando: celular sem PC
  ligado não recebe resposta.
- A Evolution API/Baileys mudam com frequência e podem parar após atualização do WhatsApp;
  a troca de provedor (WPPConnect/WAHA) mantém a arquitetura e é decisão do Sr Luan.
