"""Speech-to-text providers."""

from vangohear.stt.base import STTProvider, STTResult
from vangohear.stt.deepgram import DeepgramProvider
from vangohear.stt.whisper import WhisperProvider

__all__ = [
    "STTProvider",
    "STTResult", 
    "DeepgramProvider",
    "WhisperProvider"
]
