Cópia de trechos verificados do projeto C:\Users\Black\Documents\aila-agente (leitura direta em 13/12/2026). Nada aqui foi reescrito de memória.

## 1. docker-compose.yml (raiz, 45 linhas) — já existe Docker no projeto

```yaml
services:
  gmail-mcp:
    build: ./services/gmail-mcp
    container_name: aila-gmail-mcp
    restart: unless-stopped
    environment:
      MCP_PORT: "8765"
      GMAIL_TOKEN_FILE: /data/token.json
    volumes:
      - ./services/gmail-mcp/data:/data
    ports:
      - "8765:8765"

  gmail-auth:
    build: ./services/gmail-mcp
    profiles: ["auth"]
    ...
    ports:
      - "3030:3030"
    command: ["python", "-u", "auth.py"]

  searxng:
    image: searxng/searxng:latest
    container_name: aila-searxng
    restart: unless-stopped
    ports:
      - "8888:8080"
    volumes:
      - ./docker/searxng:/etc/searxng
    environment:
      - SEARXNG_BASE_URL=http://localhost:8888/
    logging:
      driver: json-file
      options:
        max-size: "1m"
        max-file: "1"
```
Padrões já usados: `container_name` com prefixo `aila-`, `restart: unless-stopped`, volume apontando para `./docker/<serviço>`, portas publicadas em localhost, log limitado.

## 2. api/main.py (186 linhas) — o servidor já é FastAPI e guarda UMA instância da AILA

- `from fastapi import FastAPI, Request, Depends, HTTPException, Header`; `app = FastAPI(title="AILA API", version="2.0.0")`.
- Porta vinda de `api/config.yaml` (`_porta = int(CONFIG.get("porta", 8000))`); CORS liberado só para loopback (`http://localhost:<porta>`, `http://127.0.0.1:<porta>`).
- Instância única compartilhada:
```python
_GLOBALS = {"AILA_GLOBAL": None}
...
from core.agent import Agent
_GLOBALS["AILA_GLOBAL"] = Agent(modo="api")
```
- Já existem módulos de rota separados que são registrados no app (ex.: `api/avisos_rotas.py`, com `router` e proteção por `AILA_API_TOKEN`).
- Módulos de rota existentes na pasta `api/`: `avisos_rotas.py`, `projetos.py`, `router.py`, `voice.py`, `wakeword.py`, `graph.py`, `network_discovery.py`.

## 3. core/agent.py — seletor de tools e loop

- `def _selecionar_tools(user_input: str, historico: list = None) -> list` está na **linha 372**.
- É chamado em dois pontos: **linha 1058** (`tools_ativas = _selecionar_tools(user_input, history.messages)`, caminho `step`) e **linha 1288** (caminho `stream_step`).
- Consequência para este plano: uma tool nova só chega ao modelo se um bloco do seletor chamar `adicionar("nome")` nos DOIS caminhos.

## 4. memory/conversations.py (392 linhas) — conversas isoladas em SQLite

- `DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "conversations.db"`.
- `class ConversationStore` com métodos: `create_conversation(title, *, modality="text")`, `list_conversations(*, include_archived=False, modality="text")`, `get_or_create_voice_conversation()`, `reset_voice_conversation()`, `get_conversation`, `get_messages`, `get_messages_page`, `get_conversation_with_messages`, `save_messages`, `rename_conversation`, `archive_conversation`, `delete_conversation`, `migrate_legacy_history`.
- A tabela tem coluna `modality TEXT NOT NULL DEFAULT 'legacy'` (houve migração `ALTER TABLE conversations ADD COLUMN modality ...`). Ou seja: já existe o padrão de uma conversa "especial" separada do chat web (a de voz).

## 5. memory/history.py — o histórico do turno aponta para uma conversa

```python
def __init__(self, conversation_id: str = None, store=None, history_file=None):
```
(linha 48) — dá para o agente trabalhar numa conversa específica do `conversations.db`.

## 6. config.py (151 linhas) — padrão de configuração

- Todas as chaves vêm do `.env` via `load_dotenv()`; nomes em português para chaves de API (ex.: `CHAVE_API_ELEVENLABS`), ingleses para o resto.
- `ELEVENLABS_API_KEY = os.environ.get("CHAVE_API_ELEVENLABS", "")` e `ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "")` (linhas 105-106).
- `GROQ_API_KEY = os.environ.get("CHAVE_API_GROQ", "")` (linha 60) — o provedor Groq já é usado no projeto.
- `AILA_API_TOKEN = (os.environ.get("AILA_API_TOKEN") or "").strip()` — "Sem valor no .env, as rotas protegidas respondem 401".
- `PROVEDOR = os.environ.get("PROVEDOR_LLM", "")`, `MODEL_NAME = os.environ.get("NOME_MODELO", "")`.

## 7. api/voice.py — TTS da ElevenLabs já pronto

- `def gerar_audio_resposta(texto: str) -> bytes:` (linha 75) — "Gera e salva um MP3 completo com a configuração atual da ElevenLabs".
- O streaming de voz (websocket) usa `ELEVENLABS_API_KEY` e `ELEVENLABS_VOICE_ID` e devolve evento `{"type": "transcript", "text": transcript}`.
- TTS hoje é streaming para o navegador; não existe função de arquivo para "nota de voz" do WhatsApp (a etapa de áudio precisa disso).

## 8. bat/ — como a AILA é iniciada hoje no Windows

`backup_segundo_cerebro.bat`, `iniciar_aila.bat`, `iniciar_aila_interface.bat`, `iniciar_aila_interface_estavel.bat`, `reiniciar_aila.bat`, `reiniciar_aila_terminal.bat`, `reset_total_aila.bat`.

## 9. Busca por WhatsApp/Evolution no projeto

`buscar_em_arquivos` por `whatsapp|evolution` não achou nenhum código da AILA: só notas do vault em backup (`backups\vault_20261206_231854\...`) e o `Projetos\portfolio` (que valida se o portfólio NÃO expõe telefone). Portanto esta integração começa do zero.
