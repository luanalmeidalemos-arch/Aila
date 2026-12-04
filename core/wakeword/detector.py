"""Detector local openWakeWord usando os artefatos já validados da AILA."""

from __future__ import annotations

from pathlib import Path


MODEL_DIR = (
    Path(__file__).resolve().parents[2]
    / "models"
    / "wakeword"
    / "aila-v2"
)
MODEL_PATH = MODEL_DIR / "aila_v2.onnx"
MELSPECTROGRAM_PATH = MODEL_DIR / "melspectrogram.onnx"
EMBEDDING_PATH = MODEL_DIR / "embedding_model.onnx"
SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280  # 80 ms


class LocalWakeWordDetector:
    """Consome quadros PCM16 mono de 80 ms e emite detecção com histerese."""

    def __init__(
        self,
        threshold: float = 0.5,
        consecutive: int = 2,
        min_dbfs: float | None = None,
    ) -> None:
        if not 0 < threshold <= 1:
            raise ValueError("O limiar do wake word deve estar entre 0 e 1.")
        if consecutive < 1:
            raise ValueError("A quantidade de quadros consecutivos deve ser positiva.")

        required = (
            MODEL_PATH,
            MODEL_PATH.with_suffix(MODEL_PATH.suffix + ".data"),
            MELSPECTROGRAM_PATH,
            EMBEDDING_PATH,
        )
        missing = [path.name for path in required if not path.is_file()]
        if missing:
            raise FileNotFoundError(
                f"Arquivos do wake word ausentes em {MODEL_DIR}: {', '.join(missing)}"
            )

        try:
            import numpy as np
            from openwakeword.model import Model
        except ImportError as error:
            raise RuntimeError(
                "Dependências do wake word ausentes no venv. "
                "Instale requirements-wakeword-test.txt nesse ambiente."
            ) from error

        self._np = np
        self._model = Model(
            wakeword_models=[str(MODEL_PATH)],
            inference_framework="onnx",
            melspec_model_path=str(MELSPECTROGRAM_PATH),
            embedding_model_path=str(EMBEDDING_PATH),
            ncpu=1,
        )
        self.threshold = threshold
        self.consecutive = consecutive
        self.min_dbfs = min_dbfs
        self._consecutive_hits = 0

    def level_dbfs(self, pcm16: bytes) -> float:
        """Retorna o nivel RMS do quadro em dBFS (0 = fundo de escala)."""
        samples = self._np.frombuffer(pcm16, dtype="<i2").astype("float32")
        if samples.size == 0:
            return -120.0
        rms = float(self._np.sqrt(self._np.mean(self._np.square(samples))))
        return 20.0 * float(self._np.log10(max(rms / 32768.0, 1e-6)))

    def process_frame(self, pcm16: bytes) -> tuple[float, bool]:
        """Retorna (score, disparou) para um único quadro PCM16 de 80 ms."""
        expected_bytes = FRAME_SAMPLES * 2
        if len(pcm16) != expected_bytes:
            raise ValueError(
                f"Quadro PCM inválido: esperados {expected_bytes} bytes, "
                f"recebidos {len(pcm16)}."
            )
        samples = self._np.frombuffer(pcm16, dtype="<i2")
        if self.min_dbfs is not None and self.level_dbfs(pcm16) < self.min_dbfs:
            # Ruido de fundo abaixo do piso nao interessa: zera a histerese
            # para que dois estalos fracos nunca se somem num disparo.
            self._consecutive_hits = 0
            return 0.0, False
        scores = self._model.predict(samples)
        score = float(next(iter(scores.values())))
        self._consecutive_hits = (
            self._consecutive_hits + 1 if score >= self.threshold else 0
        )
        triggered = self._consecutive_hits >= self.consecutive
        if triggered:
            self._consecutive_hits = 0
        return score, triggered

    def reset(self) -> None:
        self._model.reset()
        self._consecutive_hits = 0
