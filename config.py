from dotenv import load_dotenv
import os

load_dotenv()

OPENWEBUI_URL   = os.getenv("OPENWEBUI_URL", "http://localhost:3000")
OPENWEBUI_TOKEN = os.getenv("OPENWEBUI_TOKEN")
OBSIDIAN_URL    = os.getenv("OBSIDIAN_URL", "http://127.0.0.1:27123")
OBSIDIAN_TOKEN  = os.getenv("OBSIDIAN_TOKEN")
TTS_PORT        = int(os.getenv("TTS_PORT", 5050))
VOZ_PADRAO      = os.getenv("VOZ_PADRAO", "alloy")
PASTA_RAIZ      = os.getenv("PASTA_RAIZ")
