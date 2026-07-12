# ══════════════════════════════════════════════════════════
# MAIN — inicia os três juntos
# ══════════════════════════════════════════════════════════

import threading
from monitoramento import iniciar_watchdog
from tts import iniciar_tts
from https_server import iniciar_http


# ══════════════════════════════════════════════════════════
# MAIN — inicia os três juntos
# ══════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 55)
    print("  AILA Core — Watchdog + TTS + HTTP Server")
    print("=" * 55)

    # TTS em thread separada
    tts_thread = threading.Thread(target=iniciar_tts, daemon=True)
    tts_thread.start()

    # HTTP Server em thread separada
    http_thread = threading.Thread(target=iniciar_http, daemon=True)
    http_thread.start()

    # Watchdog roda na thread principal
    iniciar_watchdog()
