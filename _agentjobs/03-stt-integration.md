# 03 - STT Integration

## Overview
Speech-to-text integration supporting both Deepgram (cloud streaming) and faster-whisper (local) providers with automatic language detection for Spanish/English.

## Architecture

### Provider Pattern
```python
# src/vangohear/stt/base.py
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum

class Language(Enum):
    AUTO = "auto"
    SPANISH = "es"
    ENGLISH = "en"
    
class STTProvider(Enum):
    DEEPGRAM = "deepgram"
    WHISPER = "whisper"

@dataclass
class TranscriptSegment:
    """Single transcription segment"""
    text: str
    start_time: float
    end_time: float
    language: str
    confidence: float
    speaker: Optional[str] = None
    
@dataclass
class STTConfig:
    """STT provider configuration"""
    provider: STTProvider
    language: Language = Language.AUTO
    api_key: Optional[str] = None
    model: str = "base"  # For whisper: tiny/base/small/medium/large
    enable_punctuation: bool = True
    enable_diarization: bool = False
    
class BaseSTTProvider(ABC):
    """Abstract base class for STT providers"""
    
    def __init__(self, config: STTConfig):
        self.config = config
        
    @abstractmethod
    async def connect(self) -> None:
        """Initialize connection to STT service"""
        pass
    
    @abstractmethod
    async def process_audio(self, audio_chunk: bytes) -> AsyncIterator[TranscriptSegment]:
        """Process audio chunk and yield transcript segments"""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Clean up resources"""
        pass
```

## Deepgram Implementation

### Setup
```bash
# Install Deepgram SDK
pip install deepgram-sdk>=3.0

# Set API key
export DEEPGRAM_API_KEY="your-api-key"
```

### Implementation
```python
# src/vangohear/stt/deepgram.py
import os
import json
import asyncio
import logging
from typing import AsyncIterator, Optional
from deepgram import (
    DeepgramClient,
    LiveTranscriptionEvents,
    LiveOptions,
    Microphone
)

logger = logging.getLogger(__name__)

class DeepgramSTT(BaseSTTProvider):
    """Deepgram streaming STT provider"""
    
    def __init__(self, config: STTConfig):
        super().__init__(config)
        self.client: Optional[DeepgramClient] = None
        self.connection = None
        self.transcript_queue = asyncio.Queue()
        
    async def connect(self) -> None:
        """Initialize Deepgram WebSocket connection"""
        api_key = self.config.api_key or os.getenv("DEEPGRAM_API_KEY")
        if not api_key:
            raise ValueError("Deepgram API key required")
        
        self.client = DeepgramClient(api_key)
        
        # Configure live transcription options
        options = LiveOptions(
            model="nova-2",  # Latest model
            language=self._map_language(),
            punctuate=self.config.enable_punctuation,
            diarize=self.config.enable_diarization,
            smart_format=True,
            encoding="linear16",
            sample_rate=16000,
            channels=1
        )
        
        # Create WebSocket connection
        self.connection = self.client.listen.live.v("1")
        
        # Register event handlers
        self.connection.on(LiveTranscriptionEvents.Transcript, self._on_transcript)
        self.connection.on(LiveTranscriptionEvents.Error, self._on_error)
        
        # Start connection
        await self.connection.start(options)
        logger.info("Deepgram connection established")
    
    def _map_language(self) -> str:
        """Map language enum to Deepgram language code"""
        mapping = {
            Language.AUTO: "multi",  # Auto-detect
            Language.SPANISH: "es",
            Language.ENGLISH: "en-US"
        }
        return mapping.get(self.config.language, "multi")
    
    async def _on_transcript(self, result: Any) -> None:
        """Handle transcript event from Deepgram"""
        try:
            transcript = result.channel.alternatives[0].transcript
            if transcript:
                segment = TranscriptSegment(
                    text=transcript,
                    start_time=result.start,
                    end_time=result.start + result.duration,
                    language=result.channel.alternatives[0].language or "unknown",
                    confidence=result.channel.alternatives[0].confidence,
                    speaker=result.channel.alternatives[0].words[0].speaker if 
                           self.config.enable_diarization and result.channel.alternatives[0].words else None
                )
                await self.transcript_queue.put(segment)
        except Exception as e:
            logger.error(f"Error processing transcript: {e}")
    
    async def _on_error(self, error: Any) -> None:
        """Handle Deepgram errors"""
        logger.error(f"Deepgram error: {error}")
    
    async def process_audio(self, audio_chunk: bytes) -> AsyncIterator[TranscriptSegment]:
        """Send audio to Deepgram and yield transcripts"""
        if not self.connection:
            raise RuntimeError("Not connected to Deepgram")
        
        # Send audio chunk
        await self.connection.send(audio_chunk)
        
        # Yield any available transcripts
        while not self.transcript_queue.empty():
            yield await self.transcript_queue.get()
    
    async def disconnect(self) -> None:
        """Close Deepgram connection"""
        if self.connection:
            await self.connection.finish()
            logger.info("Deepgram connection closed")
```

## Faster-Whisper Implementation

### Setup
```bash
# Install faster-whisper
pip install faster-whisper

# Download models (automatic on first use)
# Models: tiny, base, small, medium, large-v3
```

### Implementation
```python
# src/vangohear/stt/whisper.py
import asyncio
import numpy as np
import logging
from typing import AsyncIterator, Optional, List
from faster_whisper import WhisperModel
from collections import deque
import time

logger = logging.getLogger(__name__)

class WhisperSTT(BaseSTTProvider):
    """Local Whisper STT using faster-whisper"""
    
    def __init__(self, config: STTConfig):
        super().__init__(config)
        self.model: Optional[WhisperModel] = None
        self.audio_buffer = deque()
        self.buffer_duration = 5.0  # Process every 5 seconds
        self.last_process_time = time.time()
        
    async def connect(self) -> None:
        """Initialize Whisper model"""
        model_size = self.config.model or "base"
        
        # Load model with CPU/GPU auto-detection
        self.model = WhisperModel(
            model_size,
            device="auto",  # Uses GPU if available
            compute_type="auto",
            download_root="./models"
        )
        
        logger.info(f"Loaded Whisper model: {model_size}")
    
    async def process_audio(self, audio_chunk: bytes) -> AsyncIterator[TranscriptSegment]:
        """Buffer audio and process periodically"""
        if not self.model:
            raise RuntimeError("Whisper model not loaded")
        
        # Convert bytes to float32 array
        audio_array = np.frombuffer(audio_chunk, dtype=np.int16).astype(np.float32) / 32768.0
        self.audio_buffer.extend(audio_array)
        
        # Check if buffer is ready for processing
        current_time = time.time()
        if current_time - self.last_process_time >= self.buffer_duration:
            # Process buffered audio
            audio_data = np.array(self.audio_buffer)
            self.audio_buffer.clear()
            self.last_process_time = current_time
            
            # Run transcription
            segments, info = await self._transcribe(audio_data)
            
            # Yield segments
            for segment in segments:
                yield TranscriptSegment(
                    text=segment.text.strip(),
                    start_time=segment.start,
                    end_time=segment.end,
                    language=info.language or self._detect_language(segment.text),
                    confidence=segment.avg_logprob if hasattr(segment, 'avg_logprob') else 0.9
                )
    
    async def _transcribe(self, audio: np.ndarray) -> tuple:
        """Run Whisper transcription in thread pool"""
        loop = asyncio.get_event_loop()
        
        # Determine language setting
        if self.config.language == Language.AUTO:
            language = None  # Auto-detect
        else:
            language = self.config.language.value
        
        # Run in executor to avoid blocking
        segments, info = await loop.run_in_executor(
            None,
            lambda: self.model.transcribe(
                audio,
                language=language,
                task="transcribe",
                beam_size=5,
                best_of=5,
                vad_filter=True,  # Voice activity detection
                vad_parameters=dict(
                    threshold=0.6,
                    min_silence_duration_ms=500,
                    speech_pad_ms=400
                )
            )
        )
        
        return list(segments), info
    
    def _detect_language(self, text: str) -> str:
        """Simple language detection based on common words"""
        spanish_words = {'el', 'la', 'de', 'que', 'y', 'en', 'un', 'es'}
        english_words = {'the', 'is', 'at', 'which', 'on', 'and', 'a', 'an'}
        
        words = set(text.lower().split())
        spanish_score = len(words & spanish_words)
        english_score = len(words & english_words)
        
        if spanish_score > english_score:
            return "es"
        elif english_score > spanish_score:
            return "en"
        else:
            return "unknown"
    
    async def disconnect(self) -> None:
        """Clean up resources"""
        self.audio_buffer.clear()
        self.model = None
        logger.info("Whisper model unloaded")
```

## STT Factory

```python
# src/vangohear/stt/factory.py
from typing import Optional
from .base import BaseSTTProvider, STTProvider, STTConfig
from .deepgram import DeepgramSTT
from .whisper import WhisperSTT

class STTFactory:
    """Factory for creating STT providers"""
    
    @staticmethod
    def create(config: STTConfig) -> BaseSTTProvider:
        """Create STT provider based on configuration"""
        providers = {
            STTProvider.DEEPGRAM: DeepgramSTT,
            STTProvider.WHISPER: WhisperSTT
        }
        
        provider_class = providers.get(config.provider)
        if not provider_class:
            raise ValueError(f"Unknown STT provider: {config.provider}")
        
        return provider_class(config)
```

## Performance Comparison

| Provider | Latency | Accuracy | Cost | Offline | Auto-Language |
|----------|---------|----------|------|---------|---------------|
| Deepgram | <500ms | 95%+ | $0.0125/min | No | Yes |
| Whisper-base | 2-3s | 85-90% | Free | Yes | Yes |
| Whisper-large | 5-10s | 92-95% | Free | Yes | Yes |

## Testing

```python
# tests/test_stt_providers.py
import pytest
import asyncio
from vangohear.stt.factory import STTFactory
from vangohear.stt.base import STTConfig, STTProvider, Language

@pytest.mark.asyncio
async def test_deepgram_connection():
    """Test Deepgram connection and basic transcription"""
    config = STTConfig(
        provider=STTProvider.DEEPGRAM,
        language=Language.AUTO
    )
    
    stt = STTFactory.create(config)
    await stt.connect()
    
    # Test with sample audio
    with open("tests/fixtures/sample.wav", "rb") as f:
        audio = f.read()
    
    segments = []
    async for segment in stt.process_audio(audio):
        segments.append(segment)
    
    assert len(segments) > 0
    await stt.disconnect()

@pytest.mark.asyncio
async def test_whisper_local():
    """Test local Whisper transcription"""
    config = STTConfig(
        provider=STTProvider.WHISPER,
        model="tiny",  # Fast for testing
        language=Language.SPANISH
    )
    
    stt = STTFactory.create(config)
    await stt.connect()
    
    # Process test audio
    # ...
    
    await stt.disconnect()
```

## Optimization Tips

### Deepgram
- Use `nova-2` model for best accuracy
- Enable VAD (voice activity detection)
- Adjust `endpointing` for faster final transcripts
- Use multichannel for speaker separation

### Whisper
- Use `tiny` or `base` for real-time performance
- Enable VAD to skip silence
- Use GPU acceleration when available
- Implement sliding window for long sessions

## Next Steps
1. Implement provider classes
2. Set up API credentials
3. Create test fixtures
4. Benchmark performance
5. Move to `04-data-pipeline.md`

---
**Status**: 🔵 Ready for Implementation
**Dependencies**: deepgram-sdk, faster-whisper
**Estimated Time**: 3-4 days