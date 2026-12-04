"""Abstrações e provedores de Speech-to-Text em streaming."""

from .base import STTEvent, STTEventType, StreamingSTT
from .nemotron import NemotronStreamingSTT

__all__ = ["STTEvent", "STTEventType", "StreamingSTT", "NemotronStreamingSTT"]
