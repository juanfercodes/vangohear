"""Base STT provider interface."""

from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional, List, Dict, Any
from dataclasses import dataclass
import asyncio
import logging

from vangohear.models import Segment, Language

logger = logging.getLogger(__name__)


@dataclass
class STTResult:
    """Result from STT processing."""
    text: str
    language: Optional[Language] = None
    confidence: Optional[float] = None
    is_final: bool = True
    alternatives: Optional[List[Dict[str, Any]]] = None
    metadata: Optional[Dict[str, Any]] = None


class STTProvider(ABC):
    """Abstract base class for STT providers."""
    
    def __init__(self, config):
        """
        Initialize STT provider.
        
        Args:
            config: STTConfig object
        """
        self.config = config
        self.language = config.language
        self.sample_rate = 16000  # Standard for STT
        self.segments: List[Segment] = []
        self.segment_idx = 0
        self._session_started = False
        
    @abstractmethod
    async def start_session(self) -> None:
        """Start a new STT session."""
        pass
    
    @abstractmethod
    async def process_audio(self, audio_chunk: bytes) -> Optional[STTResult]:
        """
        Process an audio chunk.
        
        Args:
            audio_chunk: Raw audio bytes
            
        Returns:
            STTResult if transcription available, None otherwise
        """
        pass
    
    @abstractmethod
    async def end_session(self) -> Optional[STTResult]:
        """
        End the STT session and get final results.
        
        Returns:
            Final STTResult if available
        """
        pass
    
    async def transcribe_stream(self, audio_stream: AsyncIterator[bytes]) -> AsyncIterator[Segment]:
        """
        Transcribe an audio stream to segments.
        
        Args:
            audio_stream: Stream of audio chunks
            
        Yields:
            Segment objects with transcription
        """
        try:
            # Start session
            await self.start_session()
            self._session_started = True
            
            # Process audio chunks
            async for chunk in audio_stream:
                result = await self.process_audio(chunk)
                
                if result and result.text:
                    segment = self._create_segment(result)
                    self.segments.append(segment)
                    yield segment
                    
            # Get final results
            final_result = await self.end_session()
            if final_result and final_result.text:
                segment = self._create_segment(final_result)
                self.segments.append(segment)
                yield segment
                
        except Exception as e:
            logger.error(f"STT error: {e}")
            raise
        finally:
            if self._session_started:
                await self.cleanup()
    
    def _create_segment(self, result: STTResult) -> Segment:
        """Create a segment from STT result."""
        self.segment_idx += 1
        
        # Create segment with timing (will be updated by pipeline)
        segment = Segment(
            idx=self.segment_idx,
            start="00:00:00.000",  # Will be updated
            end="00:00:00.000",    # Will be updated
            text=result.text,
            language=result.language.value if result.language else "auto",
            confidence=result.confidence,
            is_final=result.is_final,
            metadata=result.metadata
        )
        
        return segment
    
    async def cleanup(self) -> None:
        """Clean up provider resources."""
        self._session_started = False
        logger.debug(f"STT provider cleanup: {len(self.segments)} segments")
    
    def get_provider_name(self) -> str:
        """Get the provider name."""
        return self.__class__.__name__.replace("Provider", "").lower()
    
    def supports_streaming(self) -> bool:
        """Check if provider supports real-time streaming."""
        return True  # Override in subclasses if needed