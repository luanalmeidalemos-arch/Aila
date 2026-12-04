"""Teste isolado do detector local de wake word da AILA (sem agente/API)."""

from __future__ import annotations

import argparse
import csv
import queue
import sys
import time
from fractions import Fraction
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models" / "wakeword" / "aila-v2"
MODEL_PATH = MODEL_DIR / "aila_v2.onnx"
MELSPECTROGRAM_PATH = MODEL_DIR / "melspectrogram.onnx"
EMBEDDING_PATH = MODEL_DIR / "embedding_model.onnx"
FRAME_SAMPLES = 1280  # 80 ms em 16 kHz, formato usado pelo openWakeWord.
SAMPLE_RATE = 16000


def listar_microfones(sd) -> None:
    host_apis = sd.query_hostapis()
    for indice, device in enumerate(sd.query_devices()):
        canais = int(device["max_input_channels"])
        if canais <= 0:
            continue
        host = host_apis[int(device["hostapi"])]["name"]
        marca = ">" if indice == sd.default.device[0] else " "
        print(
            f"{marca} {indice:3d} {device['name']} | {host} | "
            f"{canais} canal(is) | {device['default_samplerate']:.0f} Hz"
        )


def carregar_dependencias():
    try:
        import numpy as np
        import sounddevice as sd
        import soundfile as sf
        from scipy.signal import resample_poly
        from openwakeword.model import Model
    except ImportError as error:
        faltando = error.name or "dependencia desconhecida"
        raise RuntimeError(
            f"Dependencia ausente: {faltando}. Instale as dependencias de teste "
            "somente no ambiente virtual do projeto."
        ) from error
    return np, sd, sf, resample_poly, Model


def criar_detector(Model):
    faltando = [
        path.name
        for path in (MODEL_PATH, MODEL_PATH.with_suffix(MODEL_PATH.suffix + ".data"),
                     MELSPECTROGRAM_PATH, EMBEDDING_PATH)
        if not path.is_file()
    ]
    if faltando:
        raise FileNotFoundError(
            f"Arquivos do detector ausentes em {MODEL_DIR}: {', '.join(faltando)}"
        )

    # Usa os quatro artefatos locais da AILA. Esta inicializacao nao baixa modelos.
    return Model(
        wakeword_models=[str(MODEL_PATH)],
        inference_framework="onnx",
        melspec_model_path=str(MELSPECTROGRAM_PATH),
        embedding_model_path=str(EMBEDDING_PATH),
        ncpu=1,
    )


def converter_para_pcm16_16k(samples, source_rate, np, resample_poly):
    mono = np.asarray(samples, dtype=np.float32)
    if source_rate != SAMPLE_RATE:
        ratio = Fraction(SAMPLE_RATE, source_rate)
        mono = resample_poly(mono, ratio.numerator, ratio.denominator)

    esperado = int(round(len(samples) * SAMPLE_RATE / source_rate))
    if len(mono) > esperado:
        mono = mono[:esperado]
    elif len(mono) < esperado:
        mono = np.pad(mono, (0, esperado - len(mono)))

    pcm = np.clip(np.rint(mono * 32768.0), -32768, 32767)
    return pcm.astype(np.int16, copy=False)


def avaliar_amostras(model, samples, origem, args, np, on_detect):
    consecutivos = 0
    maior_score = 0.0
    contagem_acima = 0
    scores = []
    deteccoes = 0
    ultimo_disparo = -args.cooldown

    for inicio in range(0, len(samples) - FRAME_SAMPLES + 1, FRAME_SAMPLES):
        frame = samples[inicio:inicio + FRAME_SAMPLES]
        resultado = model.predict(frame)
        score = float(next(iter(resultado.values())))
        scores.append(score)
        maior_score = max(maior_score, score)
        contagem_acima += score >= args.threshold
        consecutivos = consecutivos + 1 if score >= args.threshold else 0
        if args.show_scores and score >= 0.05:
            print(f"[{inicio / SAMPLE_RATE:6.2f}s] score={score:.4f}")
        if consecutivos >= args.consecutive:
            fim_frame = inicio + FRAME_SAMPLES
            tempo = fim_frame / SAMPLE_RATE
            if tempo - ultimo_disparo >= args.cooldown:
                deteccoes += 1
                ultimo_disparo = tempo
                on_detect(tempo, score, origem)
            consecutivos = 0

    return {
        "scores": scores,
        "max": maior_score,
        "above": contagem_acima,
        "detections": deteccoes,
        "frames": len(scores),
    }


def testar_wav(args, np, sf, resample_poly, model, on_detect):
    caminho = args.wav.resolve()
    if not caminho.is_file():
        raise FileNotFoundError(f"Arquivo WAV nao encontrado: {caminho}")

    audio, source_rate = sf.read(caminho, dtype="float32", always_2d=True)
    if audio.size == 0:
        raise ValueError("O WAV nao contem audio.")
    # Igual ao pipeline Android validado: o detector usa o canal zero.
    pcm = converter_para_pcm16_16k(audio[:, args.channel], source_rate, np, resample_poly)
    resultado = avaliar_amostras(model, pcm, caminho.name, args, np, on_detect)
    print(
        f"WAV: {caminho.name} | {source_rate} Hz, {audio.shape[1]} canal(is) | "
        f"{len(pcm) / SAMPLE_RATE:.2f} s"
    )
    imprimir_resumo(resultado, args.threshold)

    if args.reference_csv:
        comparar_csv(args.reference_csv.resolve(), resultado["scores"], np)


def comparar_csv(caminho, scores, np):
    if not caminho.is_file():
        raise FileNotFoundError(f"CSV de referencia nao encontrado: {caminho}")
    with caminho.open("r", encoding="utf-8-sig", newline="") as arquivo:
        android = [float(linha["score"]) for linha in csv.DictReader(arquivo)]
    quantidade = min(len(android), len(scores))
    if quantidade < 8:
        print("Comparacao Android ignorada: CSV/WAV tem poucos frames em comum.")
        return

    android_array = np.asarray(android[:quantidade], dtype=np.float64)
    python_array = np.asarray(scores[:quantidade], dtype=np.float64)
    correlacao = float(np.corrcoef(android_array[5:], python_array[5:])[0, 1])
    erro_maximo = float(np.max(np.abs(android_array - python_array)))
    print(
        f"Comparacao Android/Python: {quantidade} frames | "
        f"correlacao={correlacao:.5f} | diferenca absoluta maxima={erro_maximo:.5f}"
    )


def imprimir_resumo(resultado, threshold):
    print(
        f"Frames: {resultado['frames']} | score maximo: {resultado['max']:.4f} | "
        f"frames >= {threshold:.2f}: {resultado['above']} | "
        f"disparos (2 frames consecutivos): {resultado['detections']}"
    )


def executar_ao_vivo(args, np, sd, resample_poly, model, on_detect):
    if args.device is None:
        device = sd.default.device[0]
    else:
        device = args.device
    if device is None or int(device) < 0:
        raise RuntimeError("Nenhum microfone padrao; informe --device.")

    info = sd.query_devices(device=int(device), kind="input")
    canais_max = int(info["max_input_channels"])
    if args.channel < 0 or args.channel >= canais_max:
        raise ValueError(
            f"Canal {args.channel} invalido para {info['name']} ({canais_max} canais)."
        )

    source_rate = int(round(info["default_samplerate"]))
    blocksize = int(round(source_rate * 0.080))
    blocos = queue.Queue(maxsize=20)
    perdas = {"count": 0}
    contadores = {"frames": 0, "max": 0.0, "above": 0, "detections": 0}
    consecutivos = 0
    ultimo_disparo = -args.cooldown

    def callback(indata, _frames, _tempo, status):
        if status:
            perdas["count"] += 1
        try:
            blocos.put_nowait(indata.copy())
        except queue.Full:
            perdas["count"] += 1

    print(f"Microfone: {info['name']} (dispositivo {device}, canal {args.channel})")
    print(f"Captura: {source_rate} Hz | modelo: 16000 Hz | frame: 80 ms")
    print("Aguardando a palavra AILA. Ctrl+C encerra o teste.")

    inicio_teste = time.perf_counter()
    try:
        with sd.InputStream(
        device=int(device),
        samplerate=source_rate,
        channels=args.channel + 1,
        dtype="float32",
        blocksize=blocksize,
        callback=callback,
        ):
            while True:
                bloco = blocos.get()
                pcm = converter_para_pcm16_16k(
                    bloco[:, args.channel], source_rate, np, resample_poly
                )
                # O callback visa 80 ms; divide ou junta defensivamente se o driver variar.
                for inicio in range(0, len(pcm) - FRAME_SAMPLES + 1, FRAME_SAMPLES):
                    frame = pcm[inicio:inicio + FRAME_SAMPLES]
                    scores = model.predict(frame)
                    score = float(next(iter(scores.values())))
                    contadores["frames"] += 1
                    contadores["max"] = max(contadores["max"], score)
                    contadores["above"] += score >= args.threshold
                    consecutivos = consecutivos + 1 if score >= args.threshold else 0
                    if args.show_scores and score >= 0.05:
                        print(f"score={score:.4f}")
                    elapsed = time.perf_counter() - inicio_teste
                    if consecutivos >= args.consecutive and elapsed - ultimo_disparo >= args.cooldown:
                        contadores["detections"] += 1
                        ultimo_disparo = elapsed
                        on_detect(elapsed, score, info["name"])
                        consecutivos = 0
    except KeyboardInterrupt:
        print("\nTeste encerrado pelo usuario.")
    finally:
        duracao = time.perf_counter() - inicio_teste
        print(
            f"Resumo: {duracao:.1f}s | {contadores['frames']} frames | "
            f"score maximo {contadores['max']:.4f} | "
            f"frames >= {args.threshold:.2f}: {contadores['above']} | "
            f"disparos: {contadores['detections']} | blocos perdidos/avisos: {perdas['count']}"
        )


def main():
    parser = argparse.ArgumentParser(
        description="Testa o detector AILA em WAV ou ao vivo, sem enviar audio a AILA."
    )
    parser.add_argument("--wav", type=Path, help="Avalia um WAV sem abrir o microfone.")
    parser.add_argument("--reference-csv", type=Path,
                        help="CSV de scores Android pareado com --wav (opcional).")
    parser.add_argument("--list-devices", action="store_true",
                        help="Lista entradas de audio sem carregar o modelo.")
    parser.add_argument("--device", type=int, help="Indice atual do microfone sounddevice.")
    parser.add_argument("--channel", type=int, default=0, help="Canal zero-based (padrao: 0).")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--consecutive", type=int, default=2)
    parser.add_argument("--cooldown", type=float, default=1.5,
                        help="Segundos entre disparos ao vivo (padrao: 1.5).")
    parser.add_argument("--show-scores", action="store_true",
                        help="Mostra scores acima de 0.05 para calibracao.")
    args = parser.parse_args()

    if not 0.0 < args.threshold <= 1.0:
        parser.error("--threshold deve estar entre 0 e 1.")
    if args.consecutive < 1 or args.channel < 0 or args.cooldown < 0:
        parser.error("--consecutive deve ser positivo; canal e cooldown nao podem ser negativos.")
    if args.reference_csv and not args.wav:
        parser.error("--reference-csv exige --wav.")

    try:
        import sounddevice as sd
        if args.list_devices:
            listar_microfones(sd)
            return 0

        np, sd, sf, resample_poly, Model = carregar_dependencias()
        model = criar_detector(Model)
        deteccoes = []

        def on_detect(tempo, score, origem):
            deteccoes.append((tempo, score))
            print(f"[AILA detectada] {origem} | t={tempo:.2f}s | score={score:.4f}", flush=True)

        if args.wav:
            testar_wav(args, np, sf, resample_poly, model, on_detect)
        else:
            executar_ao_vivo(args, np, sd, resample_poly, model, on_detect)
    except Exception as error:
        print(f"Erro no teste do wake word: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
