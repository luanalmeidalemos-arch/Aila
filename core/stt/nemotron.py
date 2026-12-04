"""Adaptador local de streaming Nemotron para sherpa-onnx."""

from __future__ import annotations

import threading
from pathlib import Path

from .base import StreamingSTT, STTEvent, STTEventType


DEFAULT_MODEL_DIR = (
    Path(__file__).resolve().parents[2]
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
_RECOGNIZER_CACHE = {}
_RECOGNIZER_CACHE_LOCK = threading.Lock()
_INFERENCE_LOCK = threading.Lock()


class NemotronStreamingSTT(StreamingSTT):
    """Consome PCM16 mono em chunks e emite parciais e transcrições finais."""

    def __init__(
        self,
        sample_rate: int = 16000,
        language: str = "pt-BR",
        num_threads: int = 2,
        model_dir: Path | str = DEFAULT_MODEL_DIR,
    ) -> None:
        super().__init__()
        self.sample_rate = sample_rate
        self.language = language
        self.num_threads = num_threads
        self.model_dir = Path(model_dir)
        self._recognizer = None
        self._stream = None
        self._last_partial = ""

    @staticmethod
    def _result_text(recognizer, stream) -> str:
        result = recognizer.get_result(stream)
        text = result if isinstance(result, str) else result.text
        return text.strip()

    def start(self) -> None:
        if self._recognizer is not None:
            return

        missing = [
            filename
            for filename in MODEL_FILES.values()
            if not (self.model_dir / filename).is_file()
        ]
        if missing:
            raise FileNotFoundError(
                f"Arquivos do Nemotron ausentes em {self.model_dir}: "
                + ", ".join(missing)
            )

        try:
            import sherpa_onnx
        except ImportError as error:
            raise RuntimeError(
                "sherpa-onnx não está instalado no ambiente virtual da AILA. "
                "Instale as dependências do projeto nesse ambiente."
            ) from error

        cache_key = (str(self.model_dir.resolve()), self.sample_rate, self.num_threads)
        with _RECOGNIZER_CACHE_LOCK:
            self._recognizer = _RECOGNIZER_CACHE.get(cache_key)
            if self._recognizer is None:
                self._recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
                    tokens=str(self.model_dir / MODEL_FILES["tokens"]),
                    encoder=str(self.model_dir / MODEL_FILES["encoder"]),
                    decoder=str(self.model_dir / MODEL_FILES["decoder"]),
                    joiner=str(self.model_dir / MODEL_FILES["joiner"]),
                    num_threads=self.num_threads,
                    sample_rate=self.sample_rate,
                    enable_endpoint_detection=True,
                    provider="cpu",
                )
                _RECOGNIZER_CACHE[cache_key] = self._recognizer
        with _INFERENCE_LOCK:
            self._stream = self._recognizer.create_stream()
            self._stream.set_option("language", self.language)

    def _emit_final(self, text: str) -> None:
        text = text.strip()
        if text:
            self._emit(STTEvent(STTEventType.END_OF_SPEECH, text=text))
            self._emit(STTEvent(STTEventType.FINAL_TRANSCRIPT, text=text))
        self._last_partial = ""

    def _decode_ready(self) -> None:
        while self._recognizer.is_ready(self._stream):
            self._recognizer.decode_stream(self._stream)
            text = self._result_text(self._recognizer, self._stream)
            if text and text != self._last_partial:
                self._last_partial = text
                self._emit(STTEvent(STTEventType.PARTIAL_TRANSCRIPT, text=text))

    def send_audio(self, audio_chunk: bytes) -> None:
        if self._recognizer is None or self._stream is None:
            raise RuntimeError("Nemotron não foi iniciado; chame start() antes de enviar áudio.")
        if not audio_chunk:
            return

        try:
            import numpy as np

            samples = np.frombuffer(audio_chunk, dtype="<i2").astype(np.float32) / 32768.0
        except Exception as error:
            raise ValueError(f"Chunk PCM16 inválido: {error}") from error

        with _INFERENCE_LOCK:
            self._stream.accept_waveform(self.sample_rate, samples)
            self._decode_ready()

            if self._recognizer.is_endpoint(self._stream):
                self._emit_final(self._result_text(self._recognizer, self._stream))
                self._recognizer.reset(self._stream)
                self._stream.set_option("language", self.language)

    def stop(self) -> None:
        if self._recognizer is None or self._stream is None:
            return
        with _INFERENCE_LOCK:
            self._stream.input_finished()
            self._decode_ready()
            self._emit_final(self._result_text(self._recognizer, self._stream))

    def reset(self) -> None:
        """Descarta o turno atual e prepara o stream para uma nova frase."""
        if self._recognizer is None or self._stream is None:
            return
        with _INFERENCE_LOCK:
            self._recognizer.reset(self._stream)
            self._stream.set_option("language", self.language)
            self._last_partial = ""

    def close(self) -> None:
        self._stream = None
        self._recognizer = None
        self._last_partial = ""
