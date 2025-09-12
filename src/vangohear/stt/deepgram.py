"""Deepgram STT provider for real-time streaming."""

import asyncio
import json
import logging
from typing import Optional, Dict, Any
import websockets
from urllib.parse import urlencode

from vangohear.stt.base import STTProvider, STTResult
from vangohear.models import Language

logger = logging.getLogger(__name__)


class DeepgramProvider(STTProvider):
    """Deepgram real-time STT provider (<1s latency)."""
    
    def __init__(self, config):
        """Initialize Deepgram provider."""
        super().__init__(config)
        self.api_key = config.api_key.get_secret_value() if config.api_key else None
        self.ws_url = "wss://api.deepgram.com/v1/listen"
        self.websocket = None
        self.receive_task = None
        self.results_queue = asyncio.Queue()
        
        # Deepgram options
        self.options = {
            "encoding": "linear16",
            "sample_rate": self.sample_rate,
            "channels": 1,
            "punctuate": True,
            "interim_results": True,
            "utterance_end_ms": "1000",
            "vad_events": True,
            "smart_format": True,
        }
        
        # Language configuration
        if self.language != "auto":
            # Map our language codes to Deepgram's
            lang_map = {
                "es": "es",
                "en": "en-US"
            }
            self.options["language"] = lang_map.get(self.language, "en-US")
        else:
            # Auto-detect language
            self.options["detect_language"] = True
    
    async def start_session(self) -> None:
        """Start Deepgram WebSocket session."""
        if not self.api_key:
            raise ValueError("Deepgram API key not configured")
        
        try:
            # Build WebSocket URL with options
            query_params = urlencode(self.options)
            url = f"{self.ws_url}?{query_params}"
            
            # Connect with authentication
            headers = {
                "Authorization": f"Token {self.api_key}"
            }
            
            logger.info("Connecting to Deepgram WebSocket...")
            self.websocket = await websockets.connect(url, extra_headers=headers)
            
            # Start receive task
            self.receive_task = asyncio.create_task(self._receive_loop())
            
            logger.info("Deepgram session started")
            
        except Exception as e:
            logger.error(f"Failed to start Deepgram session: {e}")
            raise
    
    async def process_audio(self, audio_chunk: bytes) -> Optional[STTResult]:
        """
        Send audio to Deepgram and get transcription.
        
        Args:
            audio_chunk: Raw audio bytes (16kHz, mono, 16-bit PCM)
            
        Returns:
            STTResult if available
        """
        if not self.websocket:
            logger.error("WebSocket not connected")
            return None
        
        try:
            # Send audio to Deepgram
            await self.websocket.send(audio_chunk)
            
            # Check for results (non-blocking)
            try:
                result = self.results_queue.get_nowait()
                return result
            except asyncio.QueueEmpty:
                return None
                
        except Exception as e:
            logger.error(f"Error processing audio: {e}")
            return None
    
    async def _receive_loop(self) -> None:
        """Receive messages from Deepgram WebSocket."""
        try:
            while self.websocket:
                message = await self.websocket.recv()
                
                # Parse JSON response
                try:
                    data = json.loads(message)
                    
                    # Handle different message types
                    if data.get("type") == "Results":
                        result = self._parse_result(data)
                        if result:
                            await self.results_queue.put(result)
                    
                    elif data.get("type") == "Metadata":
                        logger.debug(f"Deepgram metadata: {data}")
                    
                    elif data.get("type") == "SpeechStarted":
                        logger.debug("Speech started")
                    
                    elif data.get("type") == "UtteranceEnd":
                        logger.debug("Utterance ended")
                        
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse Deepgram response: {e}")
                    
        except websockets.exceptions.ConnectionClosed:
            logger.info("Deepgram WebSocket closed")
        except Exception as e:
            logger.error(f"Receive loop error: {e}")
    
    def _parse_result(self, data: Dict[str, Any]) -> Optional[STTResult]:
        """Parse Deepgram transcription result."""
        try:
            channel = data.get("channel", {})
            alternatives = channel.get("alternatives", [])
            
            if not alternatives:
                return None
            
            # Get best alternative
            best = alternatives[0]
            transcript = best.get("transcript", "").strip()
            
            if not transcript:
                return None
            
            # Extract metadata
            confidence = best.get("confidence", 0.0)
            is_final = data.get("is_final", False)
            
            # Detect language if available
            language = None
            if data.get("channel", {}).get("detected_language"):
                lang_code = data["channel"]["detected_language"]
                if lang_code.startswith("es"):
                    language = Language.SPANISH
                elif lang_code.startswith("en"):
                    language = Language.ENGLISH
            
            # Create result
            result = STTResult(
                text=transcript,
                language=language,
                confidence=confidence,
                is_final=is_final,
                alternatives=[alt for alt in alternatives[1:3]],  # Include top 3
                metadata={
                    "duration": data.get("duration", 0),
                    "start": data.get("start", 0)
                }
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to parse result: {e}")
            return None
    
    async def end_session(self) -> Optional[STTResult]:
        """End Deepgram session and get final results."""
        try:
            if self.websocket:
                # Send finalize message
                finalize_msg = json.dumps({"type": "Finalize"})
                await self.websocket.send(finalize_msg)
                
                # Wait for final results (with timeout)
                try:
                    result = await asyncio.wait_for(
                        self.results_queue.get(), 
                        timeout=2.0
                    )
                    return result
                except asyncio.TimeoutError:
                    logger.debug("No final results from Deepgram")
                
                # Close WebSocket
                await self.websocket.close()
                self.websocket = None
            
            if self.receive_task:
                self.receive_task.cancel()
                try:
                    await self.receive_task
                except asyncio.CancelledError:
                    pass
                self.receive_task = None
                
        except Exception as e:
            logger.error(f"Error ending session: {e}")
        
        return None
    
    async def cleanup(self) -> None:
        """Clean up Deepgram resources."""
        await self.end_session()
        await super().cleanup()
    
    def supports_streaming(self) -> bool:
        """Deepgram supports real-time streaming."""
        return True