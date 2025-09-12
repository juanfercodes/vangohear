"""Main transcription pipeline."""

import asyncio
import signal
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path
from datetime import datetime
import time

from vangohear.audio.capture import AudioCapture
from vangohear.audio.vad import AudioProcessor
from vangohear.config import Settings
from vangohear.models import SessionMetadata, Segment, Transcript
from vangohear.stt import STTProvider, DeepgramProvider, WhisperProvider
from vangohear.session import SessionManager

logger = logging.getLogger(__name__)

class TranscriptionPipeline:
    """Main pipeline orchestrating audio → STT → serialization."""
    
    def __init__(self, settings: Settings, session_title: str):
        """
        Initialize pipeline.
        
        Args:
            settings: Application settings
            session_title: Session title/name
        """
        self.settings = settings
        self.session_title = session_title
        self.segment_idx = 0
        self.segments = []
        self.running = False
        self.shutdown_event = asyncio.Event()
        
        # Create session metadata
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        safe_title = "".join(c for c in session_title if c.isalnum() or c in " -_").strip()
        safe_title = safe_title.replace(" ", "_")
        
        self.session = SessionMetadata(
            id=f"{timestamp}-{safe_title}",
            title=session_title,
            started_at=datetime.now(),
            provider=settings.stt.provider,
            language_mode=settings.stt.language
        )
        
        # Setup output directory
        self.output_dir = settings.output.directory / self.session.id
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Components
        self.audio_capture = AudioCapture(settings.audio)
        self.audio_processor = AudioProcessor(settings.audio)
        self.stt_provider = self._create_stt_provider()
        self.session_manager = SessionManager(settings, self.session, self.output_dir)
        
        # Audio queue for STT processing
        self.audio_queue = asyncio.Queue(maxsize=100)
        
        # Transcript storage
        self.transcript = Transcript(
            session=self.session,
            segments=[]
        )
        
        # Timing
        self.start_time = None
        
        # Metrics
        self.metrics = {
            "chunks_processed": 0,
            "chunks_dropped": 0,
            "bytes_processed": 0,
            "segments_transcribed": 0
        }
    
    def _create_stt_provider(self) -> STTProvider:
        """Create the appropriate STT provider."""
        if self.settings.stt.provider == "deepgram":
            logger.info("Using Deepgram STT provider (real-time)")
            return DeepgramProvider(self.settings.stt)
        elif self.settings.stt.provider == "whisper":
            logger.info("Using Whisper STT provider (near-real-time)")
            return WhisperProvider(self.settings.stt)
        else:
            raise ValueError(f"Unknown STT provider: {self.settings.stt.provider}")
    
    async def run(self, input_mode: str = "mic") -> None:
        """
        Run the transcription pipeline.
        
        Args:
            input_mode: Audio input mode (mic, system, dual, aggregate)
        """
        self.running = True
        self.start_time = time.time()
        logger.info(f"Starting pipeline for session: {self.session.id}")
        logger.info(f"Output directory: {self.output_dir}")
        logger.info(f"STT Provider: {self.settings.stt.provider}")
        
        # Set up signal handlers for graceful shutdown
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, self._signal_handler)
        
        try:
            # Run pipeline components
            await self._run_pipeline(input_mode)
            
        except asyncio.CancelledError:
            logger.info("Pipeline cancelled")
        except Exception as e:
            logger.error(f"Pipeline error: {e}")
            raise
        finally:
            await self._cleanup()
    
    async def _run_pipeline(self, input_mode: str) -> None:
        """Run the main pipeline logic."""
        # Create tasks for pipeline components
        tasks = []
        
        # Audio capture task
        audio_task = asyncio.create_task(
            self._audio_capture_loop(input_mode)
        )
        tasks.append(audio_task)
        
        # STT processing task
        stt_task = asyncio.create_task(
            self._stt_processing_loop()
        )
        tasks.append(stt_task)
        
        # Metrics reporting task
        metrics_task = asyncio.create_task(
            self._metrics_reporter()
        )
        tasks.append(metrics_task)
        
        # Wait for shutdown or error
        try:
            await self.shutdown_event.wait()
        finally:
            # Cancel all tasks
            for task in tasks:
                task.cancel()
            
            # Wait for tasks to complete
            await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _audio_capture_loop(self, input_mode: str) -> None:
        """Audio capture and processing loop."""
        try:
            logger.info(f"Starting audio capture with mode: {input_mode}")
            
            # Start audio capture
            audio_stream = self.audio_capture.start(input_mode)
            
            # Process with VAD if enabled
            if self.settings.audio.use_vad:
                audio_stream = self.audio_processor.process_stream(audio_stream)
            
            # Process audio chunks
            async for chunk in audio_stream:
                self.metrics["chunks_processed"] += 1
                self.metrics["bytes_processed"] += len(chunk)
                
                # Queue audio for STT processing
                try:
                    self.audio_queue.put_nowait(chunk)
                except asyncio.QueueFull:
                    self.metrics["chunks_dropped"] += 1
                    logger.warning("Audio queue full, dropping chunk")
                
                # Log progress
                if self.metrics["chunks_processed"] % 100 == 0:
                    logger.debug(f"Processed {self.metrics['chunks_processed']} chunks")
                
                # Check for shutdown
                if self.shutdown_event.is_set():
                    break
                    
        except Exception as e:
            logger.error(f"Audio capture error: {e}")
            self.shutdown_event.set()
    
    async def _stt_processing_loop(self) -> None:
        """Process audio through STT provider."""
        try:
            logger.info("Starting STT processing")
            
            # Start STT session
            await self.stt_provider.start_session()
            
            while not self.shutdown_event.is_set():
                try:
                    # Get audio from queue with timeout
                    chunk = await asyncio.wait_for(
                        self.audio_queue.get(),
                        timeout=1.0
                    )
                    
                    # Process through STT
                    result = await self.stt_provider.process_audio(chunk)
                    
                    if result and result.text:
                        # Create segment with timing
                        segment = self._create_timed_segment(result)
                        self.segments.append(segment)
                        self.transcript.segments.append(segment)
                        self.metrics["segments_transcribed"] += 1
                        
                        # Log transcription
                        logger.info(f"[{segment.language}] {segment.text}")
                        
                        # Save to stream file
                        await self.session_manager.save_segment(segment)
                        
                        # Here we would send to webhooks
                        
                except asyncio.TimeoutError:
                    continue
                except Exception as e:
                    logger.error(f"STT processing error: {e}")
            
            # Get final results
            final_result = await self.stt_provider.end_session()
            if final_result and final_result.text:
                segment = self._create_timed_segment(final_result)
                self.segments.append(segment)
                self.transcript.segments.append(segment)
                logger.info(f"Final: {segment.text}")
                
        except Exception as e:
            logger.error(f"STT loop error: {e}")
            self.shutdown_event.set()
    
    def _create_timed_segment(self, result) -> Segment:
        """Create a segment with proper timing."""
        current_time = time.time() - self.start_time if self.start_time else 0
        
        # Format times
        start_time = self._format_time(max(0, current_time - 2))  # Approximate
        end_time = self._format_time(current_time)
        
        self.segment_idx += 1
        segment = Segment(
            idx=self.segment_idx,
            start=start_time,
            end=end_time,
            text=result.text,
            language=result.language.value if result.language else "auto",
            confidence=result.confidence,
            is_final=result.is_final
        )
        
        return segment
    
    def _format_time(self, seconds: float) -> str:
        """Format seconds to HH:MM:SS.mmm"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"
    
    async def _metrics_reporter(self) -> None:
        """Report metrics periodically."""
        while not self.shutdown_event.is_set():
            await asyncio.sleep(self.settings.pipeline.metrics_interval)
            
            logger.info(f"Pipeline metrics: {self.metrics}")
            
            # Reset some metrics
            self.metrics["chunks_dropped"] = 0
    
    def _signal_handler(self, signum, frame) -> None:
        """Handle shutdown signals."""
        logger.info(f"Received signal {signum}, shutting down...")
        self.shutdown_event.set()
    
    async def _cleanup(self) -> None:
        """Clean up resources."""
        logger.info("Cleaning up pipeline...")
        
        # Stop audio capture
        await self.audio_capture.stop()
        
        # Mark session as ended
        self.session.ended_at = datetime.now()
        self.transcript.session.ended_at = self.session.ended_at
        
        # Save final transcript and summary
        await self.session_manager.save_final_transcript(self.transcript)
        self.session_manager.save_summary(self.metrics)
        
        # Close session manager
        self.session_manager.close()
        
        logger.info(f"Pipeline cleanup complete. Session: {self.session.id}")