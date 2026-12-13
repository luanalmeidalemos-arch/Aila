import os
from dotenv import load_dotenv

load_dotenv()  # lê o arquivo .env na raiz do projeto e popula os.environ

def _flag(nome: str, padrao: bool = False) -> bool:
    return os.environ.get(nome, "1" if padrao else "0").strip().lower() in {"1", "true", "yes", "on"}

# Passos visíveis em tempo real (SSE do chat + relator de terminal).
# AILA_PASSOS=0 desliga tudo e o stream volta a mandar só delta/done.
AILA_PASSOS = _flag("AILA_PASSOS", True)


def _limite_contexto(nome: str, padrao: int) -> int:
    try:
        return max(0, int(os.environ.get(nome, str(padrao))))
    except ValueError:
        return padrao


def _segundos_env(nome: str, padrao: float) -> float:
    try:
        return max(0.0, float(os.environ.get(nome, str(padrao))))
    except (TypeError, ValueError):
        return padrao


# Limites aplicados apenas à cópia do histórico enviada à LLM.
CTX_TOOL_ATIVO_CHARS = _limite_contexto("CTX_TOOL_ATIVO_CHARS", 8000)
CTX_TOOL_ANTIGO_CHARS = _limite_contexto("CTX_TOOL_ANTIGO_CHARS", 600)
CTX_TOOL_ITERACAO_ANTERIOR_CHARS = _limite_contexto("CTX_TOOL_ITERACAO_ANTERIOR_CHARS", 4000)
CTX_MAX_MENSAGENS = _limite_contexto("CTX_MAX_MENSAGENS", 24)
CTX_RECENTES_INTEIRAS = _limite_contexto("CTX_RECENTES_INTEIRAS", 8)
CTX_LIMITE_TEXTO = _limite_contexto("CTX_LIMITE_TEXTO", 2000)
CTX_LIMITE_TOTAL_CHARS = _limite_contexto("CTX_LIMITE_TOTAL_CHARS", 40000)
OBSIDIAN_BUSCA_MAX_ARQUIVOS = _limite_contexto("OBSIDIAN_BUSCA_MAX_ARQUIVOS", 6)
OBSIDIAN_BUSCA_MAX_MATCHES_POR_ARQUIVO = _limite_contexto("OBSIDIAN_BUSCA_MAX_MATCHES_POR_ARQUIVO", 2)
OBSIDIAN_BUSCA_CONTEXTO_CHARS = _limite_contexto("OBSIDIAN_BUSCA_CONTEXTO_CHARS", 160)
OBSIDIAN_BUSCA_MAX_CHARS = _limite_contexto("OBSIDIAN_BUSCA_MAX_CHARS", 6000)
HIST_TOOL_MAX_CHARS = _limite_contexto("HIST_TOOL_MAX_CHARS", 30000)
CLASSIFICADOR_PROMPT_COMPACTO = _flag("CLASSIFICADOR_PROMPT_COMPACTO", True)
# Passos visíveis em tempo real (chat web, terminal). AILA_PASSOS=0 desliga tudo
# sem tocar em código: o stream volta a mandar só delta/done.
AILA_PASSOS = _flag("AILA_PASSOS", True)
CLASSIFICADOR_MSGS = _limite_contexto("CLASSIFICADOR_MSGS", 6)
CLASSIFICADOR_CHARS_MSG = _limite_contexto("CLASSIFICADOR_CHARS_MSG", 500)
# Espera por silêncio antes de enviar a fala. O "curto" só vale com o modo
# adaptativo ligado e PRECISA ser menor que o normal: com o normal em 1.0,
# o antigo 1.5 fazia o adaptativo esperar mais justamente no fim de frase.
VOZ_SILENCIO_ENVIO_S = _segundos_env("VOZ_SILENCIO_ENVIO_S", 1.0)
VOZ_SILENCIO_ADAPTATIVO = _flag("VOZ_SILENCIO_ADAPTATIVO", False)
VOZ_SILENCIO_CURTO_S = _segundos_env("VOZ_SILENCIO_CURTO_S", 0.6)

try:
    VOZ_MAX_CHARS = max(0, int(os.environ.get("VOZ_MAX_CHARS", "450")))
except ValueError:
    VOZ_MAX_CHARS = 450

# Groq API key - definida no arquivo .env (veja .env.example)
GROQ_API_KEY = os.environ.get("CHAVE_API_GROQ", "")

# Provedor de transcrição de voz no terminal e na interface web.
AILA_AUDIO_INPUT_DEVICE = os.environ.get("AILA_AUDIO_INPUT_DEVICE", "").strip()

# OpenRouter API key - definida no arquivo .env
OPENROUTER_API_KEY = os.environ.get("CHAVE_API_OPENROUTER", "")

# 9Router API key - definida no arquivo .env
CHAVE_API_9ROUTER = os.environ.get("CHAVE_API_9ROUTER", "")

CHAVE_DEEPSEEK = os.environ.get("CHAVE_API_DEEPSEEK", "")

# OpenCode Zen API key - definida no arquivo .env (opcional por enquanto)
CHAVE_OPENCODE = os.environ.get("CHAVE_API_OPENCODE", "")

# NVIDIA (build.nvidia.com / Nemotron) — provedor "nvidia" já ligado no llm_client; falta só a chave no .env
CHAVE_API_NVIDIA = os.environ.get("CHAVE_API_NVIDIA", "")
MODELO_NVIDIA = os.environ.get("NOME_MODELO_NVIDIA", "").strip()
NVIDIA_BASE_URL = os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")

# Qual provedor usar: "groq" ou "openrouter"
PROVEDOR = os.environ.get("PROVEDOR_LLM", "")

# Modelo padrão (ajuste conforme disponibilidade do provedor escolhido)
MODEL_NAME = os.environ.get("NOME_MODELO", "")

# Pasta dentro do vault do Obsidian onde a AILA salva memórias (defina no .env)
# Ex: OBSIDIAN_MEMORY_PATH=/home/usuario/Documents/SecondBrain/AILA/Memoria
BASE_FOLDER = os.environ.get("BASE_FOLDER", "")

# Subpasta dentro do vault onde ficam as notas geradas pela AILA
MEMORY_PATH = os.environ.get("MEMORY_PATH", "CONHECIMENTO-IA")

# github token para acessar repositórios privados (defina no .env)
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")

# Obsidian MCP URL e token (defina no .env)
OBSIDIAN_MCP_URL = os.environ.get("OBSIDIAN_MCP_URL", "https://127.0.0.1:27124/mcp/")
OBSIDIAN_MCP_TOKEN = os.environ.get("OBSIDIAN_MCP_TOKEN", "")

GMAIL_MCP_CLIENT_ID = os.environ.get("GMAIL_MCP_CLIENT_ID", "")
GMAIL_MCP_CLIENT_SECRET = os.environ.get("GMAIL_MCP_CLIENT_SECRET", "")

# ElevenLabs (voz da AILA) — definidas no .env
ELEVENLABS_API_KEY = os.environ.get("CHAVE_API_ELEVENLABS", "")
ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "")

# Home Assistant (controle de aparelhos de casa)
HA_URL = os.environ.get("HA_URL", "http://localhost:8123")
HA_TOKEN = os.environ.get("HA_TOKEN", "")

# Token da API local (segurança) — definir AILA_API_TOKEN no .env.
# Sem valor no .env, as rotas protegidas respondem 401 (não há fallback fixo).
AILA_API_TOKEN = (os.environ.get("AILA_API_TOKEN") or "").strip()

# System prompt da AILA — montado a partir dos arquivos em core/prompts/
# (personalidade.md + regras.md + ferramentas.md + ajustes_aprendidos.md).
# memory/history.py importa SYSTEM_PROMPT daqui — o nome não pode mudar.
_PROMPT_BASE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "core", "prompts")
PROMPT_VERSAO = "unico"  # switch removido: core/prompts/ é a única fonte (consolidado 26/10/2026)
_PROMPT_DIR = _PROMPT_BASE_DIR  # v2 consolidado: core/prompts/ e a unica fonte (26/10/2026)

LIMITE_RESULTADO_AGENTE = 4000

def _ler_prompt(nome: str) -> str:
    try:
        with open(os.path.join(_PROMPT_DIR, nome), "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""


_prompt_partes = [
    _ler_prompt("personalidade.md"),
    _ler_prompt("regras.md"),
    _ler_prompt("ferramentas.md"),
    
]
SYSTEM_PROMPT = "\n\n---\n\n".join(p for p in _prompt_partes if p)

_ajustes = _ler_prompt("ajustes_aprendidos.md")
if _ajustes:
    SYSTEM_PROMPT += "\n\n---\n\n## Ajustes que a AILA aprendeu\n\n" + _ajustes
    
_capacidades = _ler_prompt("CAPACIDADES_ATUAIS.md")
if _capacidades:
    SYSTEM_PROMPT += "\n\n---\n\n## Capacidades atuais\n\n" + _capacidades

SYSTEM_PROMPT += "\n\n---\n\nResponda em português do Brasil."


