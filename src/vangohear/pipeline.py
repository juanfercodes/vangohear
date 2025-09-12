"""Main transcription pipeline."""

import asyncio
import signal
import logging
from typing import Optional, Dict, Any
from pathlib import Path
from datetime import datetime

from .audio.capture import AudioCapture
from .audio.vad import AudioProcessor
from .config import Settings
from .models import SessionMetadata, Segment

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
        
        # Metrics
        self.metrics = {
            "chunks_processed": 0,
            "chunks_dropped": 0,
            "bytes_processed": 0
        }
    
    async def run(self, input_mode: str = "mic") -> None:
        """
        Run the transcription pipeline.
        
        Args:
            input_mode: Audio input mode (mic, system, dual, aggregate)
        """
        self.running = True
        logger.info(f"Starting pipeline for session: {self.session.id}")
        logger.info(f"Output directory: {self.output_dir}")
        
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
                
                # Here we would send to STT provider
                # For now, just log progress
                if self.metrics["chunks_processed"] % 100 == 0:
                    logger.debug(f"Processed {self.metrics['chunks_processed']} chunks")
                
                # Check for shutdown
                if self.shutdown_event.is_set():
                    break
                    
        except Exception as e:
            logger.error(f"Audio capture error: {e}")
            self.shutdown_event.set()
    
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
        
        # Save final transcript (placeholder for now)
        await self._save_transcript()
        
        logger.info(f"Pipeline cleanup complete. Session: {self.session.id}")
    
    async def _save_transcript(self) -> None:
        """Save the final transcript."""
        # For now, just save a summary file
        summary_file = self.output_dir / "session_summary.txt"
        
        with open(summary_file, "w") as f:
            f.write(f"Session: {self.session.title}\n")
            f.write(f"ID: {self.session.id}\n")
            f.write(f"Started: {self.session.started_at}\n")
            f.write(f"Ended: {self.session.ended_at}\n")
            f.write(f"Provider: {self.session.provider}\n")
            f.write(f"Language: {self.session.language_mode}\n")
            f.write(f"\nMetrics:\n")
            f.write(f"  Chunks processed: {self.metrics['chunks_processed']}\n")
            f.write(f"  Bytes processed: {self.metrics['bytes_processed']}\n")
            f.write(f"  Segments: {len(self.segments)}\n")
        
        logger.info(f"Saved session summary to {summary_file}")