#!/usr/bin/env python3
"""Test audio capture with microphone."""

import asyncio
import sys
import os
import signal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from vangohear.config import Settings
from vangohear.pipeline import TranscriptionPipeline
from vangohear.logging_config import setup_logging

async def test_capture():
    """Test audio capture for 5 seconds."""
    print("🎤 Testing Audio Capture")
    print("=" * 40)
    print("This will capture audio from your microphone for 2 seconds...")
    print("Say something to test voice activity detection!")
    print("Press Ctrl+C to stop early\n")
    
    # Setup logging
    setup_logging("INFO")
    
    # Create settings
    settings = Settings()
    settings.audio.use_vad = True  # Enable VAD to detect speech
    settings.audio.vad_aggressiveness = 1  # Less aggressive for better detection
    
    # Create pipeline
    pipeline = TranscriptionPipeline(settings, "Audio Test")
    
    print(f"Session ID: {pipeline.session.id}")
    print(f"Output directory: {pipeline.output_dir}")
    print("\nStarting audio capture...")
    
    # Run pipeline with timeout
    try:
        # Create a task for the pipeline
        pipeline_task = asyncio.create_task(pipeline.run("mic"))
        
        # Wait for 2 seconds for faster testing
        await asyncio.sleep(2)
        
        print("\n✅ Stopping capture...")
        
        # Signal shutdown
        pipeline.shutdown_event.set()
        
        # Wait for pipeline to finish with proper cancellation
        try:
            await asyncio.wait_for(pipeline_task, timeout=2.0)
        except asyncio.TimeoutError:
            pipeline_task.cancel()
            try:
                await pipeline_task
            except asyncio.CancelledError:
                pass
        
    except KeyboardInterrupt:
        print("\n⚠️ Interrupted by user")
        pipeline.shutdown_event.set()
        if 'pipeline_task' in locals():
            await pipeline_task
    
    # Check results
    print("\n" + "=" * 40)
    print("Results:")
    print(f"  Chunks processed: {pipeline.metrics['chunks_processed']}")
    print(f"  Bytes processed: {pipeline.metrics['bytes_processed']}")
    
    # Check if summary was saved
    summary_file = pipeline.output_dir / "session_summary.txt"
    if summary_file.exists():
        print(f"  Summary saved: {summary_file}")
        print("\nSummary content:")
        with open(summary_file) as f:
            print(f.read())
    
    return pipeline.metrics['chunks_processed'] > 0

if __name__ == "__main__":
    success = asyncio.run(test_capture())
    sys.exit(0 if success else 1)