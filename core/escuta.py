"""
Escuta do servidor: grava a resposta do Sr Luan no microfone do PC.

Usada pelo core/avisos.py quando a AILA FALOU pela caixa de som do servidor
(nenhum navegador aberto): depois do aviso ela liga o microfone, espera ele
falar ("já tomei", "daqui a 10 minutos"), transcreve e resolve o aviso.

Fim da fala por energia (VAD simples), sem biblioteca extra além de numpy:
  1. calibra o ruído de fundo nos primeiros 0.4 s;
  2. começa a gravar quando o volume passa de max(limiar_min, ruído*2.5);
  3. termina após 1 s de silêncio (ou 10 s de fala);
  4. sem ninguém falar em `janela_s`, desiste (o reaviso cuida do resto).

Requer:  pip install sounddevice   (numpy já vem com o Whisper)
"""
import io
import wave

from core.log import get_logger

_log = get_logger("escuta")

TAXA = 16000


class Detector:
    """Decide início/fim da fala a partir do volume (RMS) de cada pedaço."""

    def __init__(self, janela_s=12.0, calibracao_s=0.4, limiar_min=0.015,
                 mult_ruido=2.5, silencio_fim_s=1.0, max_fala_s=10.0, min_fala_s=0.3):
        self.janela_s, self.calibracao_s = janela_s, calibracao_s
        self.limiar_min, self.mult_ruido = limiar_min, mult_ruido
        self.silencio_fim_s, self.max_fala_s, self.min_fala_s = silencio_fim_s, max_fala_s, min_fala_s
        self.t = 0.0
        self.ruido = 0.0
        self.falando = False
        self.t_ini = 0.0
        self.t_ultima_voz = 0.0

    def processar(self, rms: float, dt: float) -> str:
        """Devolve: calibrando | aguardando | falando | fim | timeout."""
        self.t += dt
        if self.t <= self.calibracao_s:
            self.ruido = max(self.ruido, rms)
            return "calibrando"
        limiar = max(self.limiar_min, self.ruido * self.mult_ruido)
        voz = rms > limiar
        if not self.falando:
            if voz:
                self.falando, self.t_ini, self.t_ultima_voz = True, self.t, self.t
                return "falando"
            return "timeout" if self.t > self.janela_s else "aguardando"
        if voz:
            self.t_ultima_voz = self.t
        if self.t - self.t_ultima_voz >= self.silencio_fim_s:
            if self.t_ultima_voz - self.t_ini >= self.min_fala_s:
                return "fim"
            self.falando = False          # estalo curto: falso alarme
            return "aguardando"
        if self.t - self.t_ini >= self.max_fala_s:
            return "fim"
        return "falando"


def para_wav(amostras, taxa: int = TAXA) -> bytes:
    """float32 [-1, 1] (ou int16) mono -> WAV 16-bit mono."""
    import numpy as np
    a = np.asarray(amostras)
    if a.dtype != np.int16:
        a = (np.clip(a, -1.0, 1.0) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(a.tobytes())
    return buf.getvalue()


def ouvir_do_microfone(janela_s: float = 12.0, dispositivo=None):
    """Bloqueia até a pessoa falar e parar. Devolve WAV 16 kHz mono, ou None
    (ninguém falou, microfone indisponível ou biblioteca ausente)."""
    try:
        import numpy as np
        import sounddevice as sd
    except (ImportError, OSError) as e:   # OSError = PortAudio ausente
        _log.warning("escuta do servidor desligada (%s): pip install sounddevice", type(e).__name__)
        return None
    det = Detector(janela_s=janela_s)
    bloco = int(TAXA * 0.1)
    pre, gravado = [], []
    try:
        with sd.InputStream(samplerate=TAXA, channels=1, dtype="float32",
                            blocksize=bloco, device=dispositivo) as fluxo:
            while True:
                dados, _ = fluxo.read(bloco)
                x = dados[:, 0].copy()
                rms = float(np.sqrt(np.mean(x * x)))
                estado = det.processar(rms, bloco / TAXA)
                if estado == "timeout":
                    return None
                if det.falando:
                    if not gravado:
                        gravado.extend(pre)          # pré-rolagem: não corta a 1ª sílaba
                    gravado.append(x)
                else:
                    pre.append(x)
                    del pre[:-3]
                if estado == "fim":
                    return para_wav(np.concatenate(gravado))
    except Exception as e:
        _log.error("falha ao ouvir o microfone do servidor: %s: %s", type(e).__name__, e)
        return None
