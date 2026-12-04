"""One-turn microphone test: local Nemotron STT followed by the AILA agent.

This is an opt-in test harness. It does not change the normal AILA voice flow.
Speech recognition is local; the agent response uses the configured chat provider.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from test_nemotron_live import (
    MODEL_CHUNK_SECONDS,
    MODEL_DIR,
    MODEL_FILES,
    MODEL_RATE,
    read_result,
    resample_mono,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Envia uma fala reconhecida localmente ao agente da AILA."
    )
    parser.add_argument(
        "--device",
        type=int,
        default=23,
        help="Índice do microfone (padrão: 23, WASAPI listado neste PC).",
    )
    parser.add_argument(
        "--channel",
        type=int,
        choices=(0, 1),
        default=0,
        help="Canal de entrada a usar (padrão: 0).",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="Lista dispositivos de áudio e encerra.",
    )
    args = parser.parse_args()

    missing = [name for name in MODEL_FILES.values() if not (MODEL_DIR / name).is_file()]
    if missing:
        print(
            f"Erro: faltam arquivos do modelo em {MODEL_DIR}: " + ", ".join(missing),
            file=sys.stderr,
        )
        return 2

    try:
        import numpy as np
        import sherpa_onnx
        import sounddevice as sd
    except ImportError as error:
        print(
            f"Erro: dependência ausente ({error.name}). Execute com "
            ".\\venv\\Scripts\\python.exe.",
            file=sys.stderr,
        )
        return 2

    if args.list_devices:
        print(sd.query_devices())
        return 0

    try:
        device_info = sd.query_devices(device=args.device, kind="input")
    except Exception as error:
        print(f"Erro ao consultar o dispositivo {args.device}: {error}", file=sys.stderr)
        return 2

    capture_channels = min(2, int(device_info["max_input_channels"]))
    if args.channel >= capture_channels:
        print(
            f"Erro: o dispositivo oferece {capture_channels} canal(is); "
            f"o canal {args.channel} não está disponível.",
            file=sys.stderr,
        )
        return 2

    source_rate = int(round(device_info["default_samplerate"]))
    source_chunk = int(round(source_rate * MODEL_CHUNK_SECONDS))
    output_chunk = int(round(MODEL_RATE * MODEL_CHUNK_SECONDS))

    try:
        recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(MODEL_DIR / MODEL_FILES["tokens"]),
            encoder=str(MODEL_DIR / MODEL_FILES["encoder"]),
            decoder=str(MODEL_DIR / MODEL_FILES["decoder"]),
            joiner=str(MODEL_DIR / MODEL_FILES["joiner"]),
            num_threads=2,
            sample_rate=MODEL_RATE,
            enable_endpoint_detection=True,
            provider="cpu",
        )
        stream = recognizer.create_stream()
        stream.set_option("language", "pt-BR")
    except Exception as error:
        print(f"Erro ao configurar o reconhecedor local: {error}", file=sys.stderr)
        return 2

    print(f"Microfone: {device_info['name']} (dispositivo {args.device})")
    print(
        f"Captura: {source_rate} Hz, canal {args.channel}; "
        f"modelo: {MODEL_RATE} Hz, pt-BR"
    )
    print(
        "Diga uma frase curta e neutra. Após a pausa, a transcrição será "
        "enviada uma vez ao agente da AILA. Ctrl+C cancela.\n",
        flush=True,
    )

    transcript = ""
    last_partial = ""
    started = time.perf_counter()
    try:
        with sd.InputStream(
            device=args.device,
            samplerate=source_rate,
            channels=capture_channels,
            dtype="float32",
            blocksize=source_chunk,
        ) as microphone:
            while True:
                input_audio, overflowed = microphone.read(source_chunk)
                if overflowed:
                    print("Aviso: o sistema perdeu um bloco do microfone.", file=sys.stderr)

                mono = input_audio[:, args.channel]
                model_audio = resample_mono(mono, source_rate, output_chunk, np)
                stream.accept_waveform(MODEL_RATE, model_audio)

                while recognizer.is_ready(stream):
                    recognizer.decode_stream(stream)
                    partial = read_result(recognizer, stream)
                    if partial and partial != last_partial:
                        elapsed = time.perf_counter() - started
                        print(f"[parcial {elapsed:.1f}s] {partial}", flush=True)
                        last_partial = partial

                if recognizer.is_endpoint(stream):
                    transcript = read_result(recognizer, stream)
                    break
    except KeyboardInterrupt:
        print("\nCaptura cancelada pelo usuário.", flush=True)
        return 130
    except Exception as error:
        print(f"Erro ao capturar o microfone: {error}", file=sys.stderr)
        return 2

    if not transcript:
        try:
            stream.input_finished()
            while recognizer.is_ready(stream):
                recognizer.decode_stream(stream)
            transcript = read_result(recognizer, stream)
        except Exception as error:
            print(f"Erro ao finalizar a transcrição: {error}", file=sys.stderr)
            return 2

    if not transcript:
        print("Nenhuma fala reconhecida; nada foi enviado à AILA.")
        return 1

    print(f"\nTranscrição local: {transcript}")
    print("Enviando uma mensagem ao agente da AILA...", flush=True)
    try:
        from core.agent import Agent

        agent = Agent(modo="terminal")
        response = agent.step(transcript)
        agent._exibir_resposta(response)
    except Exception as error:
        print(f"Erro durante a resposta da AILA: {error}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
