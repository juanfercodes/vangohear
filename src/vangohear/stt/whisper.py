"""Whisper STT provider for near-real-time transcription."""

import asyncio
import logging
import time
from typing import Optional, List
import numpy as np

from vangohear.stt.base import STTProvider, STTResult
from vangohear.models import Language

logger = logging.getLogger(__name__)

# Import faster-whisper if available
try:
    from faster_whisper import WhisperModel
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    logger.warning("faster-whisper not installed. Whisper provider will not be available.")


class WhisperProvider(STTProvider):
    """Whisper near-real-time STT provider (2-5s latency)."""
    
    def __init__(self, config):
        """Initialize Whisper provider."""
        super().__init__(config)
        
        if not WHISPER_AVAILABLE:
            raise ImportError("faster-whisper not installed. Run: pip install faster-whisper")
        
        # Whisper configuration
        self.model_size = config.whisper_model or "base"
        self.device = config.whisper_device or "cpu"
        self.compute_type = config.whisper_compute_type or "int8"
        self.buffer_duration = config.whisper_buffer  # seconds
        
        # Audio buffer for accumulating chunks
        self.audio_buffer = []
        self.buffer_start_time = None
        self.last_process_time = time.time()
        
        # Initialize model
        self.model = None
        self._initialize_model()
        
        # Language settings
        self.whisper_language = None
        if self.language != "auto":
            # Map our language codes to Whisper's
            lang_map = {
                "es": "es",
                "en": "en"
            }
            self.whisper_language = lang_map.get(self.language)
    
    def _initialize_model(self) -> None:
        """Initialize Whisper model."""
        try:
            logger.info(f"Loading Whisper model: {self.model_size} on {self.device}")
            
            self.model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                download_root=None,  # Use default cache
                local_files_only=False
            )
            
            logger.info("Whisper model loaded successfully")
            
        except Exception as e:
            logger.error(f"Failed to load Whisper model: {e}")
            raise
    
    async def start_session(self) -> None:
        """Start Whisper session."""
        self.audio_buffer = []
        self.buffer_start_time = time.time()
        self.last_process_time = time.time()
        logger.info("Whisper session started")
    
    async def process_audio(self, audio_chunk: bytes) -> Optional[STTResult]:
        """
        Buffer audio and process when buffer is full.
        
        Args:
            audio_chunk: Raw audio bytes (16kHz, mono, 16-bit PCM)
            
        Returns:
            STTResult when buffer is processed
        """
        if not self.model:
            logger.error("Whisper model not initialized")
            return None
        
        # Add chunk to buffer
        self.audio_buffer.append(audio_chunk)
        
        # Calculate buffer duration
        buffer_size = sum(len(chunk) for chunk in self.audio_buffer)
        # 16kHz, 16-bit (2 bytes) mono audio
        buffer_duration = buffer_size / (16000 * 2)
        
        # Process if buffer duration exceeded or timeout
        current_time = time.time()
        time_since_last = current_time - self.last_process_time
        
        should_process = (
            buffer_duration >= self.buffer_duration or
            (time_since_last >= self.buffer_duration * 2 and buffer_size > 0)
        )
        
        if should_process:
            result = await self._process_buffer()
            self.last_process_time = current_time
            return result
        
        return None
    
    async def _process_buffer(self) -> Optional[STTResult]:
        """Process accumulated audio buffer."""
        if not self.audio_buffer:
            return None
        
        try:
            # Combine buffer into single audio array
            audio_bytes = b''.join(self.audio_buffer)
            
            # Convert bytes to numpy array (16-bit PCM to float32)
            audio_array = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Clear buffer for next batch
            self.audio_buffer = []
            
            # Run Whisper transcription in executor to avoid blocking
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._transcribe_audio,
                audio_array
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Error processing buffer: {e}")
            return None
    
    def _transcribe_audio(self, audio_array: np.ndarray) -> Optional[STTResult]:
        """
        Transcribe audio using Whisper model.
        
        Args:
            audio_array: Audio as numpy float32 array
            
        Returns:
            STTResult with transcription
        """
        try:
            # Transcribe with Whisper
            segments, info = self.model.transcribe(
                audio_array,
                language=self.whisper_language,
                task="transcribe",
                beam_size=5,
                best_of=5,
                temperature=0.0,
                vad_filter=True,
                vad_parameters={
                    "threshold": 0.5,
                    "min_speech_duration_ms": 250,
                    "max_speech_duration_s": float('inf'),
                    "min_silence_duration_ms": 2000,
                    "window_size_samples": 1024,
                    "speech_pad_ms": 400
                }
            )
            
            # Collect transcription segments
            transcription = []
            total_confidence = 0.0
            segment_count = 0
            
            for segment in segments:
                text = segment.text.strip()
                if text:
                    transcription.append(text)
                    # Whisper doesn't provide confidence, estimate based on no_speech_prob
                    confidence = 1.0 - segment.no_speech_prob
                    total_confidence += confidence
                    segment_count += 1
            
            if not transcription:
                return None
            
            # Combine transcription
            full_text = " ".join(transcription)
            
            # Calculate average confidence
            avg_confidence = total_confidence / segment_count if segment_count > 0 else 0.0
            
            # Detect language
            language = None
            if info.language:
                if info.language == "es":
                    language = Language.SPANISH
                elif info.language == "en":
                    language = Language.ENGLISH
            
            # Create result
            result = STTResult(
                text=full_text,
                language=language,
                confidence=avg_confidence,
                is_final=True,  # Whisper always returns final results
                metadata={
                    "language_probability": info.language_probability,
                    "duration": info.duration,
                    "segments": segment_count
                }
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Whisper transcription error: {e}")
            return None
    
    async def end_session(self) -> Optional[STTResult]:
        """Process any remaining audio in buffer."""
        if self.audio_buffer:
            return await self._process_buffer()
        return None
    
    async def cleanup(self) -> None:
        """Clean up Whisper resources."""
        self.audio_buffer = []
        await super().cleanup()
    
    def supports_streaming(self) -> bool:
        """Whisper supports near-real-time (buffered) streaming."""
        return True