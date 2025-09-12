"""Voice Activity Detection using WebRTC VAD."""

import webrtcvad
import numpy as np
import logging
from collections import deque
from typing import Tuple, Optional, AsyncIterator

logger = logging.getLogger(__name__)

class VoiceActivityDetector:
    """WebRTC VAD for robust voice detection."""
    
    def __init__(self, 
                 aggressiveness: int = 2,
                 sample_rate: int = 16000,
                 frame_duration: int = 30):
        """
        Initialize VAD.
        
        Args:
            aggressiveness: 0-3, higher = more aggressive filtering
            sample_rate: Must be 8000, 16000, 32000, or 48000
            frame_duration: Frame size in ms (10, 20, or 30)
        """
        # Validate parameters
        if sample_rate not in [8000, 16000, 32000, 48000]:
            raise ValueError(f"Sample rate {sample_rate} not supported. Use 8000, 16000, 32000, or 48000")
        
        if frame_duration not in [10, 20, 30]:
            raise ValueError(f"Frame duration {frame_duration}ms not supported. Use 10, 20, or 30")
        
        self.vad = webrtcvad.Vad(aggressiveness)
        self.sample_rate = sample_rate
        self.frame_duration = frame_duration
        self.frame_size = int(sample_rate * frame_duration / 1000) * 2  # bytes (16-bit samples)
        
        # Buffer for incomplete frames
        self.buffer = b''
        
        # Smoothing: require N consecutive frames for state change
        self.speech_frames = deque(maxlen=10)
        self.speech_threshold = 0.5  # 50% of frames must have speech
        
        # State tracking
        self.is_speaking = False
        self.speech_start_time: Optional[float] = None
        
        logger.info(f"VAD initialized: aggressiveness={aggressiveness}, sample_rate={sample_rate}Hz, frame={frame_duration}ms")
    
    def process_audio(self, audio_chunk: bytes) -> Tuple[bool, bytes]:
        """
        Process audio chunk and return voice activity + processed audio.
        
        Args:
            audio_chunk: Raw audio bytes
        
        Returns:
            Tuple of (has_speech, processed_audio)
        """
        # Add to buffer
        self.buffer += audio_chunk
        
        has_speech = False
        processed = b''
        
        # Process complete frames
        while len(self.buffer) >= self.frame_size:
            frame = self.buffer[:self.frame_size]
            self.buffer = self.buffer[self.frame_size:]
            
            try:
                # Check for speech
                is_speech = self.vad.is_speech(frame, self.sample_rate)
                self.speech_frames.append(is_speech)
                
                # Calculate rolling speech ratio
                if len(self.speech_frames) == self.speech_frames.maxlen:
                    speech_ratio = sum(self.speech_frames) / len(self.speech_frames)
                    has_speech = speech_ratio >= self.speech_threshold
                    
                    # Track state changes
                    if has_speech and not self.is_speaking:
                        self.is_speaking = True
                        logger.debug("Speech started")
                    elif not has_speech and self.is_speaking:
                        self.is_speaking = False
                        logger.debug("Speech ended")
                
                # Include frame if speech detected
                if has_speech or self.is_speaking:
                    processed += frame
                    
            except Exception as e:
                logger.error(f"VAD processing error: {e}")
                # On error, include the frame anyway
                processed += frame
        
        return has_speech or self.is_speaking, processed
    
    def reset(self) -> None:
        """Reset VAD state."""
        self.buffer = b''
        self.speech_frames.clear()
        self.is_speaking = False
        self.speech_start_time = None
        logger.debug("VAD state reset")

class AudioProcessor:
    """Process audio with VAD and other enhancements."""
    
    def __init__(self, config):
        """
        Initialize audio processor.
        
        Args:
            config: AudioConfig object
        """
        self.config = config
        self.vad: Optional[VoiceActivityDetector] = None
        
        if config.use_vad:
            self.vad = VoiceActivityDetector(
                aggressiveness=config.vad_aggressiveness,
                sample_rate=config.sample_rate
            )
    
    async def process_stream(self, audio_stream: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
        """
        Process audio stream with VAD and other enhancements.
        
        Args:
            audio_stream: Raw audio stream
        
        Yields:
            Processed audio chunks
        """
        async for chunk in audio_stream:
            if self.vad:
                has_speech, processed = self.vad.process_audio(chunk)
                
                # Only yield if speech detected or VAD disabled
                if has_speech or not self.config.use_vad:
                    yield processed
            else:
                # No VAD, yield everything
                yield chunk
    
    def get_stats(self) -> dict:
        """Get processing statistics."""
        stats = {
            "vad_enabled": self.config.use_vad,
            "vad_aggressiveness": self.config.vad_aggressiveness if self.config.use_vad else None,
        }
        
        if self.vad:
            stats["is_speaking"] = self.vad.is_speaking
        
        return stats