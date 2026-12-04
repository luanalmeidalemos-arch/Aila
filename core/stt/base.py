"""Contrato independente de captura para provedores de STT streaming."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from core.log import get_logger

_log = get_logger("stt")


class STTEventType(str, Enum):
    PARTIAL_TRANSCRIPT = "PARTIAL_TRANSCRIPT"
    FINAL_TRANSCRIPT = "FINAL_TRANSCRIPT"
    ERROR = "ERROR"
    END_OF_SPEECH = "END_OF_SPEECH"
    CONNECTION_STATE = "CONNECTION_STATE"


@dataclass(frozen=True)
class STTEvent:
    type: STTEventType
    text: str = ""
    message: str = ""
    state: str = ""
    metadata: dict = field(default_factory=dict)


STTCallback = Callable[[STTEvent], None]


class StreamingSTT(ABC):
    """Interface de STT que recebe chunks de áudio produzidos externamente.

    O adaptador não abre nem controla o microfone. Isso deixa a captura livre
    para ser compartilhada futuramente com o detector de wake word.
    """

    def __init__(self) -> None:
        self._callbacks: dict[STTEventType, list[STTCallback]] = {
            event_type: [] for event_type in STTEventType
        }

    def on_partial(self, callback: STTCallback) -> None:
        self._callbacks[STTEventType.PARTIAL_TRANSCRIPT].append(callback)

    def on_final(self, callback: STTCallback) -> None:
        self._callbacks[STTEventType.FINAL_TRANSCRIPT].append(callback)

    def on_error(self, callback: STTCallback) -> None:
        self._callbacks[STTEventType.ERROR].append(callback)

    def on_end_of_speech(self, callback: STTCallback) -> None:
        self._callbacks[STTEventType.END_OF_SPEECH].append(callback)

    def on_state(self, callback: STTCallback) -> None:
        self._callbacks[STTEventType.CONNECTION_STATE].append(callback)

    def _emit(self, event: STTEvent) -> None:
        for callback in tuple(self._callbacks[event.type]):
            try:
                callback(event)
            except Exception as error:
                # Um callback da aplicação não deve encerrar o loop de rede.
                _log.error("erro em callback STT tipo=%s erro=%s", event.type.value, type(error).__name__)

    @abstractmethod
    def start(self) -> None:
        """Abre a sessão de streaming."""

    @abstractmethod
    def send_audio(self, audio_chunk: bytes) -> None:
        """Envia um chunk PCM mono, little-endian, signed 16-bit."""

    @abstractmethod
    def stop(self) -> None:
        """Solicita a finalização do turno de fala atual."""

    @abstractmethod
    def close(self) -> None:
        """Fecha a sessão e libera a conexão."""
