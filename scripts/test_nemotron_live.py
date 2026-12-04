"""Isolated real-time microphone test for local Nemotron via sherpa-onnx.

This test opens the default microphone only when the user runs this script.
It does not connect to the AILA pipeline or any network service.
"""

from __future__ import annotations

import sys
import time
import argparse
from pathlib import Path


MODEL_DIR = (
    Path(__file__).resolve().parents[1]
    / "models"
    / "sherpa-onnx"
    / "sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11"
)
MODEL_FILES = {
    "encoder": "encoder.int8.onnx",
    "decoder": "decoder.int8.onnx",
    "joiner": "joiner.int8.onnx",
    "tokens": "tokens.txt",
}
MODEL_RATE = 16000
MODEL_CHUNK_SECONDS = 0.560


def read_result(recognizer, stream) -> str:
    result = recognizer.get_result(stream)
    text = result if isinstance(result, str) else result.text
    return text.strip()


def resample_mono(samples, source_rate: int, output_count: int, np):
    """Convert one 560 ms mono block to 16 kHz with anti-alias filtering."""
    cutoff_hz = 7600.0
    half_taps = 63
    offsets = np.arange(-half_taps, half_taps + 1, dtype=np.float64)
    normalized_cutoff = 2.0 * cutoff_hz / source_rate
    kernel = normalized_cutoff * np.sinc(normalized_cutoff * offsets)
    kernel *= np.hamming(len(kernel))
    kernel /= kernel.sum()

    filtered = np.convolve(samples.astype(np.float32, copy=False), kernel, mode="same")
    source_positions = np.arange(output_count, dtype=np.float64) * source_rate / MODEL_RATE
    source_indices = np.clip(np.rint(source_positions).astype(np.int64), 0, len(filtered) - 1)
    return filtered[source_indices].astype(np.float32, copy=False)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Teste isolado de reconhecimento local em tempo real pelo microfone."
    )
    parser.add_argument(
        "--device",
        type=int,
        help="Índice do dispositivo de entrada (veja --list-devices). Padrão do Windows se omitido.",
    )
    parser.add_argument(
        "--channel",
        type=int,
        choices=(0, 1),
        default=0,
        help="Canal de entrada a usar (0 ou 1; padrÃ£o: 0).",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="Lista dispositivos de áudio e encerra sem abrir o microfone.",
    )
    parser.add_argument(
        "--meter",
        action="store_true",
        help="Mostra o nível de entrada em dBFS a cada bloco de áudio.",
    )
    parser.add_argument(
        "--save-capture",
        type=Path,
        help="Opcional: salva o áudio convertido (16 kHz mono) ao encerrar.",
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

    device = args.device if args.device is not None else sd.default.device[0]
    if device is None or int(device) < 0:
        print("Erro: não há microfone de entrada padrão selecionado no Windows.", file=sys.stderr)
        return 2

    try:
        device_info = sd.query_devices(device=int(device), kind="input")
    except Exception as error:
        print(f"Erro ao consultar o microfone padrão: {error}", file=sys.stderr)
        return 2

    source_rate = int(round(device_info["default_samplerate"]))
    if args.channel >= int(device_info["max_input_channels"]):
        print(
            f"Erro: o dispositivo {device} sÃ³ oferece "
            f"{device_info['max_input_channels']} canal(is) de entrada; "
            f"o canal {args.channel} nÃ£o estÃ¡ disponÃ­vel.",
            file=sys.stderr,
        )
        return 2
    capture_channels = min(2, int(device_info["max_input_channels"]))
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

    print(f"Microfone: {device_info['name']}")
    print(
        f"Captura: {source_rate} Hz, canal {args.channel}; "
        f"modelo: {MODEL_RATE} Hz, pt-BR"
    )
    print("Fale normalmente. Pressione Ctrl+C para encerrar.\n", flush=True)

    last_partial = ""
    segment_count = 0
    captured_chunks = [] if args.save_capture else None
    started = time.perf_counter()
    try:
        with sd.InputStream(
            device=int(device),
            samplerate=source_rate,
            channels=capture_channels,
            dtype="float32",
            blocksize=source_chunk,
        ) as microphone:
            while True:
                input_audio, overflowed = microphone.read(source_chunk)
                if overflowed:
                    print("Aviso: o sistema atrasou e perdeu um bloco do microfone.", file=sys.stderr)

                if args.meter:
                    rms = float(np.sqrt(np.mean(np.square(input_audio, dtype=np.float64))))
                    dbfs = 20.0 * np.log10(max(rms, 1e-12))
                    print(f"[nível de entrada] {dbfs:.1f} dBFS", flush=True)

                if args.meter and capture_channels == 2:
                    levels = []
                    for channel_index in range(2):
                        channel_rms = float(
                            np.sqrt(
                                np.mean(
                                    np.square(input_audio[:, channel_index], dtype=np.float64)
                                )
                            )
                        )
                        channel_dbfs = 20.0 * np.log10(max(channel_rms, 1e-12))
                        levels.append(f"ch{channel_index}={channel_dbfs:.1f} dBFS")
                    print("[canais] " + " | ".join(levels), flush=True)

                mono = input_audio[:, args.channel]
                model_audio = resample_mono(mono, source_rate, output_chunk, np)
                if captured_chunks is not None:
                    captured_chunks.append(model_audio.copy())
                stream.accept_waveform(MODEL_RATE, model_audio)

                while recognizer.is_ready(stream):
                    recognizer.decode_stream(stream)
                    text = read_result(recognizer, stream)
                    if text and text != last_partial:
                        elapsed = time.perf_counter() - started
                        print(f"[parcial {elapsed:.1f}s] {text}", flush=True)
                        last_partial = text

                if recognizer.is_endpoint(stream):
                    final_text = read_result(recognizer, stream)
                    if final_text:
                        segment_count += 1
                        print(f"[final {segment_count}] {final_text}\n", flush=True)
                    recognizer.reset(stream)
                    stream.set_option("language", "pt-BR")
                    last_partial = ""
    except KeyboardInterrupt:
        print("\nEncerrando captura e finalizando o trecho atual...", flush=True)
    except Exception as error:
        print(
            "Erro ao capturar o microfone. Confira se ele está conectado, "
            f"selecionado no Windows e livre para uso: {error}",
            file=sys.stderr,
        )
        return 2

    if captured_chunks is not None and captured_chunks:
        capture_path = args.save_capture.expanduser().resolve()
        if capture_path.exists():
            print(f"Erro: não vou sobrescrever o arquivo: {capture_path}", file=sys.stderr)
            return 2
        try:
            import soundfile as sf

            capture_path.parent.mkdir(parents=True, exist_ok=True)
            sf.write(capture_path, np.concatenate(captured_chunks), MODEL_RATE, subtype="PCM_16")
            print(f"Áudio capturado salvo em: {capture_path}")
        except Exception as error:
            print(f"Erro ao salvar a captura: {error}", file=sys.stderr)
            return 2

    try:
        stream.input_finished()
        while recognizer.is_ready(stream):
            recognizer.decode_stream(stream)
        final_text = read_result(recognizer, stream)
        if final_text and final_text != last_partial:
            segment_count += 1
            print(f"[final {segment_count}] {final_text}")
        elapsed = time.perf_counter() - started
        print(f"Tempo total de captura: {elapsed:.1f} s")
    except Exception as error:
        print(f"Aviso: não foi possível finalizar o trecho atual: {error}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
