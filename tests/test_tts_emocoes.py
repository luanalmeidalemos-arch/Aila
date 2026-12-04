"""
Teste curto do TTS (ElevenLabs v3) com tags de emoção em português.

Valida que as tags PT usadas pela AILA chegam convertidas corretamente na
API (log [TTS-FINAL] impresso por core/tts.py) e que o áudio é gerado,
salvando cada MP3 em <projeto>/audio/testes/.

Uso:
    python tests/test_tts_emocoes.py

Custo: 4 frases curtas (~3-5 palavras cada) — consumo mínimo de créditos.
"""

import os
import sys
from datetime import datetime

# Garante que a raiz do projeto esteja no sys.path para importar core.tts
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.tts import sintetizar

# Frases mínimas, cada uma com UMA tag de emoção em português.
# Todas as tags abaixo existem no dicionário TAGS_EMOCAO de core/tts.py.
CASOS = [
    ("risos", "[risos] Isso foi ótimo!"),
    ("empolgada", "[empolgada] Que dia incrível!"),
    ("triste", "[triste] Sinto muito por isso."),
    ("surpresa", "[surpresa] Nossa, que novidade!"),
]

PASTA_SAIDA = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "audio", "testes",
)


def _salvar_mp3(nome: str, audio: bytes) -> str:
    """Salva os bytes de áudio na pasta de testes e devolve o caminho."""
    os.makedirs(PASTA_SAIDA, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    caminho = os.path.join(PASTA_SAIDA, f"teste_{nome}_{stamp}.mp3")
    with open(caminho, "wb") as f:
        f.write(audio)
    return caminho


def main() -> None:
    print("=" * 60)
    print("Teste TTS ElevenLabs v3 — tags de emoção (4 frases curtas)")
    print("=" * 60)

    sucessos = 0
    for nome, texto in CASOS:
        print(f"\n--- Teste [{nome}] ---")
        try:
            audio = sintetizar(texto)
        except RuntimeError as e:
            print(f"[FALHA] {e}")
            continue

        caminho = _salvar_mp3(nome, audio)
        tamanho_kb = len(audio) / 1024
        print(f"[OK] Áudio gerado: {caminho} ({tamanho_kb:.1f} KB)")
        sucessos += 1

    print("\n" + "=" * 60)
    print(f"Resultado: {sucessos}/{len(CASOS)} áudios gerados com sucesso.")
    print("=" * 60)


if __name__ == "__main__":
    main()
