"""Isolated WAV-file test for the local sherpa-onnx Nemotron streaming model.

This script never opens a microphone and never calls a network service.
"""

from __future__ import annotations

import argparse
import sys
import time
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
SAMPLE_RATE = 16000


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Transcreve um WAV local com Nemotron via sherpa-onnx. "
            "Não usa microfone nem serviços externos."
        )
    )
    parser.add_argument("wav", type=Path, help="Arquivo WAV de entrada (16 kHz).")
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=MODEL_DIR,
        help=f"Pasta do modelo (padrão: {MODEL_DIR}).",
    )
    parser.add_argument(
        "--partials",
        action="store_true",
        help="Mostra hipóteses parciais e revisões durante a alimentação em chunks.",
    )
    parser.add_argument(
        "--chunk-ms",
        type=int,
        default=560,
        help="Duração dos chunks no modo incremental (padrão: 560 ms).",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=2,
        help="Threads de CPU usadas pelo sherpa-onnx (padrão: 2).",
    )
    return parser.parse_args()


def result_text(recognizer, stream) -> str:
    """Normalize sherpa-onnx result APIs that return either str or an object."""
    result = recognizer.get_result(stream)
    value = result if isinstance(result, str) else result.text
    return value.strip()


def main() -> int:
    args = parse_args()
    wav_path = args.wav.expanduser().resolve()
    model_dir = args.model_dir.expanduser().resolve()

    if not wav_path.is_file():
        print(f"Erro: arquivo WAV não encontrado: {wav_path}", file=sys.stderr)
        return 2
    if wav_path.suffix.lower() != ".wav":
        print(f"Erro: o arquivo de entrada precisa ter extensão .wav: {wav_path}", file=sys.stderr)
        return 2
    if args.chunk_ms <= 0:
        print("Erro: --chunk-ms precisa ser maior que zero.", file=sys.stderr)
        return 2
    if args.threads <= 0:
        print("Erro: --threads precisa ser maior que zero.", file=sys.stderr)
        return 2

    missing = [name for name in MODEL_FILES.values() if not (model_dir / name).is_file()]
    if missing:
        missing_list = "\n  - ".join(missing)
        print(
            "Erro: arquivos do modelo ausentes em "
            f"{model_dir}:\n  - {missing_list}\n"
            "Extraia o pacote oficial Nemotron int8 de 560 ms nessa pasta ou use --model-dir.",
            file=sys.stderr,
        )
        return 2

    try:
        import numpy as np
        import soundfile as sf
    except ImportError as error:
        print(
            f"Erro: dependência ausente ({error.name}). "
            "Execute o script com o Python do ambiente virtual da AILA.",
            file=sys.stderr,
        )
        return 2

    try:
        import sherpa_onnx
    except ImportError:
        print(
            "Erro: sherpa-onnx não está instalado neste Python. "
            "Use .\\venv\\Scripts\\python.exe para executar o teste.",
            file=sys.stderr,
        )
        return 2

    try:
        audio, sample_rate = sf.read(wav_path, dtype="float32", always_2d=True)
    except Exception as error:
        print(f"Erro: não foi possível ler o WAV {wav_path}: {error}", file=sys.stderr)
        return 2

    if sample_rate != SAMPLE_RATE:
        print(
            f"Erro: WAV em {sample_rate} Hz; este teste requer {SAMPLE_RATE} Hz. "
            "Converta o arquivo antes de executar.",
            file=sys.stderr,
        )
        return 2
    if audio.shape[0] == 0:
        print("Erro: o WAV não contém amostras de áudio.", file=sys.stderr)
        return 2

    # O modelo espera áudio mono. A média mantém o teste simples e não abre
    # nenhum dispositivo de captura.
    samples = audio.mean(axis=1, dtype=np.float32)
    duration = len(samples) / sample_rate
    chunk_samples = max(1, round(sample_rate * args.chunk_ms / 1000))

    try:
        recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(model_dir / MODEL_FILES["tokens"]),
            encoder=str(model_dir / MODEL_FILES["encoder"]),
            decoder=str(model_dir / MODEL_FILES["decoder"]),
            joiner=str(model_dir / MODEL_FILES["joiner"]),
            num_threads=args.threads,
            sample_rate=SAMPLE_RATE,
            enable_endpoint_detection=False,
            provider="cpu",
        )
        stream = recognizer.create_stream()
        stream.set_option("language", "pt-BR")
    except Exception as error:
        print(
            "Erro ao configurar o reconhecedor. Confirme a versão do sherpa-onnx "
            f"e os arquivos do pacote do modelo: {error}",
            file=sys.stderr,
        )
        return 2

    last_text = ""
    revision_count = 0
    started = time.perf_counter()

    try:
        for start in range(0, len(samples), chunk_samples):
            stream.accept_waveform(SAMPLE_RATE, samples[start : start + chunk_samples])
            while recognizer.is_ready(stream):
                recognizer.decode_stream(stream)
                text = result_text(recognizer, stream)
                if args.partials and text and text != last_text:
                    revision_count += 1
                    elapsed = time.perf_counter() - started
                    if last_text and text.startswith(last_text):
                        change = f"+{text[len(last_text):].strip()}"
                    else:
                        change = f"revisão: {text}"
                    print(f"[parcial {elapsed:.2f}s] {change}", flush=True)
                last_text = text

        stream.input_finished()
        while recognizer.is_ready(stream):
            recognizer.decode_stream(stream)
            text = result_text(recognizer, stream)
            if args.partials and text and text != last_text:
                revision_count += 1
                elapsed = time.perf_counter() - started
                print(f"[parcial {elapsed:.2f}s] revisão: {text}", flush=True)
            last_text = text
    except Exception as error:
        print(f"Erro durante a transcrição local: {error}", file=sys.stderr)
        return 2

    processing_time = time.perf_counter() - started
    rtf = processing_time / duration
    print("\nTranscrição final:")
    print(last_text or "(nenhum texto reconhecido)")
    print(f"Duração do áudio: {duration:.3f} s")
    print(f"Tempo de processamento: {processing_time:.3f} s")
    print(f"RTF: {rtf:.4f}")
    if args.partials:
        print(f"Atualizações parciais/revisões observadas: {revision_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
