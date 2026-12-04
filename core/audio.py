"""Microphone capture and local Nemotron transcription.

Nemotron processes native-rate audio chunks while terminal capture is active.
"""

import threading
import unicodedata

import sounddevice as sd
import numpy as np

from config import AILA_AUDIO_INPUT_DEVICE

TAXA_AMOSTRAGEM = 16000  # Input rate required by Nemotron.

def _resample_mono(samples, source_rate: int, output_count: int, np):
    """Converte um bloco mono para 16 kHz com filtro antialiasing."""
    if source_rate == TAXA_AMOSTRAGEM:
        return samples[:output_count].astype(np.float32, copy=False)

    cutoff_hz = 7600.0
    half_taps = 63
    offsets = np.arange(-half_taps, half_taps + 1, dtype=np.float64)
    normalized_cutoff = 2.0 * cutoff_hz / source_rate
    kernel = normalized_cutoff * np.sinc(normalized_cutoff * offsets)
    kernel *= np.hamming(len(kernel))
    kernel /= kernel.sum()

    filtered = np.convolve(samples.astype(np.float32, copy=False), kernel, mode="same")
    positions = np.arange(output_count, dtype=np.float64) * source_rate / TAXA_AMOSTRAGEM
    indices = np.clip(np.rint(positions).astype(np.int64), 0, len(filtered) - 1)
    return filtered[indices].astype(np.float32, copy=False)


def _normalizar_nome(texto: str) -> str:
    """Minúsculas e sem acento, para comparar nomes de dispositivo."""
    return (
        unicodedata.normalize("NFKD", texto or "")
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
        .strip()
    )


def _entradas_disponiveis():
    """Lista (indice, nome) de todos os dispositivos de entrada."""
    saida = []
    for indice, info in enumerate(sd.query_devices()):
        if int(info.get("max_input_channels", 0)) > 0:
            saida.append((indice, info.get("name", "")))
    return saida


def _resolver_dispositivo_entrada(valor: str):
    """Aceita indice numerico ou nome (busca parcial, sem acento/caixa).

    Vazio -> dispositivo padrao do sistema, como antes.
    Nome nao encontrado -> RuntimeError listando as entradas, em vez de
    capturar silencio do dispositivo errado.
    """
    texto = (valor or "").strip().strip('"').strip("'")
    if not texto:
        padrao = sd.default.device[0]
        return None if padrao is None else int(padrao)

    if texto.lstrip("-").isdigit():
        return int(texto)

    alvo = _normalizar_nome(texto)
    candidatos = [
        (indice, _normalizar_nome(nome))
        for indice, nome in _entradas_disponiveis()
        if alvo in _normalizar_nome(nome)
    ]
    if candidatos:
        exatos = [item for item in candidatos if item[1] == alvo]
        return (exatos or candidatos)[0][0]

    lista = ", ".join(f"{indice}:{nome}" for indice, nome in _entradas_disponiveis())
    raise RuntimeError(
        f"Microfone '{valor}' nao encontrado. Entradas disponiveis: {lista or 'nenhuma'}"
    )


def _gravar_nemotron_ate_enter(stt) -> str:
    """Captura na taxa nativa e alimenta o reconhecedor com PCM16 a 16 kHz."""
    # Aceita indice ou nome do microfone (AILA_AUDIO_INPUT_DEVICE no .env)
    device = _resolver_dispositivo_entrada(AILA_AUDIO_INPUT_DEVICE)
    if device is None or int(device) < 0:
        raise RuntimeError("Nenhum microfone de entrada está selecionado no Windows.")

    device_info = sd.query_devices(device=int(device), kind="input")
    source_rate = int(round(device_info["default_samplerate"]))
    capture_channels = min(2, int(device_info["max_input_channels"]))
    source_chunk = int(round(source_rate * 0.560))
    output_chunk = int(round(TAXA_AMOSTRAGEM * 0.560))
    parar = threading.Event()
    resultado = {"status": "ok"}
    blocos_enviados = 0

    def escutar_enter():
        comando = input()
        if comando.strip().lower() in ("cancelar", "cancel"):
            resultado["status"] = "cancelado"
        parar.set()

    thread_enter = threading.Thread(target=escutar_enter, daemon=True)
    thread_enter.start()

    print(f"Microfone local: {device_info['name']} ({source_rate} Hz)")
    print("Fale; parciais aparecem enquanto você fala. Enter finaliza, ou digite 'cancelar'.")

    with sd.InputStream(
        device=int(device),
        samplerate=source_rate,
        channels=capture_channels,
        dtype="float32",
        blocksize=source_chunk,
    ) as microphone:
        while not parar.is_set():
            input_audio, overflowed = microphone.read(source_chunk)
            if overflowed:
                print("Aviso: o sistema perdeu um bloco do microfone.", flush=True)

            mono = input_audio[:, 0]
            model_audio = _resample_mono(mono, source_rate, output_chunk, np)
            pcm16 = np.clip(np.rint(model_audio * 32767.0), -32768, 32767)
            stt.send_audio(pcm16.astype("<i2", copy=False).tobytes())
            blocos_enviados += 1

    if resultado["status"] == "cancelado":
        return "cancelado"
    return "ok" if blocos_enviados else "vazio"


def gravar_e_transcrever() -> str:
    """Captura voz no terminal e transcreve com o Nemotron local."""
    from core.stt.nemotron import NemotronStreamingSTT
    import shutil

    stt = NemotronStreamingSTT(sample_rate=TAXA_AMOSTRAGEM)
    transcricoes_finais = []
    ultima_linha = {"tamanho": 0}

    def atualizar_linha(texto):
        largura = max(20, shutil.get_terminal_size((100, 24)).columns - 1)
        linha = texto if len(texto) <= largura else "..." + texto[-(largura - 3):]
        sobra = " " * max(0, ultima_linha["tamanho"] - len(linha))
        print("\r" + linha + sobra, end="", flush=True)
        ultima_linha["tamanho"] = len(linha)

    def mostrar_parcial(event):
        texto = " ".join([*transcricoes_finais, event.text]).strip()
        atualizar_linha(f"STT: {texto}")

    def guardar_final(event):
        transcricoes_finais.append(event.text)
        texto = " ".join(transcricoes_finais).strip()
        atualizar_linha(f"STT: {texto}")

    stt.on_partial(mostrar_parcial)
    stt.on_final(guardar_final)
    try:
        stt.start()
    except Exception as error:
        raise ValueError(f"Nao foi possivel iniciar o Nemotron local: {error}") from error

    try:
        status = _gravar_nemotron_ate_enter(stt)
        if status == "ok":
            stt.stop()
    except Exception as error:
        raise ValueError(f"Falha na captura ou transcricao local: {error}") from error
    finally:
        stt.close()

    if ultima_linha["tamanho"]:
        print()
    if status == "cancelado":
        print("Gravacao cancelada.")
        return ""
    if status == "vazio":
        print("Nenhum audio detectado.")
        return ""

    texto_final = " ".join(texto for texto in transcricoes_finais if texto)
    return " ".join(texto_final.split())
