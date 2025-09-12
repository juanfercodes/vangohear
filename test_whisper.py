#!/usr/bin/env python3
"""Test Whisper STT with audio capture."""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from vangohear.config import Settings
from vangohear.pipeline import TranscriptionPipeline
from vangohear.logging_config import setup_logging

async def test_whisper():
    """Test Whisper transcription for 5 seconds."""
    print("🎤 Testing Whisper Transcription")
    print("=" * 40)
    print("This will capture and transcribe audio for 5 seconds...")
    print("Speak clearly to test the transcription!")
    print("Press Ctrl+C to stop early\n")
    
    # Setup logging
    setup_logging("INFO")
    
    # Create settings with Whisper
    settings = Settings()
    settings.stt.provider = "whisper"
    settings.stt.whisper_model = "tiny"  # Use tiny model for fast testing
    settings.stt.whisper_buffer = 1.5    # Shorter buffer for quicker results
    settings.audio.use_vad = False       # Disable VAD to capture all audio
    settings.output.save_mode = "both"   # Save both stream and final
    
    # Create pipeline
    pipeline = TranscriptionPipeline(settings, "Whisper Test")
    
    print(f"Session ID: {pipeline.session.id}")
    print(f"Output directory: {pipeline.output_dir}")
    print(f"Provider: Whisper ({settings.stt.whisper_model} model)")
    print("\nStarting transcription...")
    print("-" * 40 + "\n")
    
    # Run pipeline with timeout
    try:
        # Create a task for the pipeline
        pipeline_task = asyncio.create_task(pipeline.run("mic"))
        
        # Wait for 5 seconds
        await asyncio.sleep(5)
        
        print("\n" + "-" * 40)
        print("✅ Stopping capture...")
        
        # Signal shutdown
        pipeline.shutdown_event.set()
        
        # Wait for pipeline to finish with proper cancellation
        try:
            await asyncio.wait_for(pipeline_task, timeout=3.0)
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
            pipeline_task.cancel()
            try:
                await pipeline_task
            except asyncio.CancelledError:
                pass
    
    # Check results
    print("\n" + "=" * 40)
    print("Results:")
    print(f"  Chunks processed: {pipeline.metrics['chunks_processed']}")
    print(f"  Bytes processed: {pipeline.metrics['bytes_processed']}")
    print(f"  Segments transcribed: {pipeline.metrics.get('segments_transcribed', 0)}")
    
    # Check output files
    output_files = [
        "stream.ndjson",
        "transcript.json", 
        "transcript.yaml",
        "transcript.srt",
        "transcript.vtt",
        "session_summary.txt"
    ]
    
    print("\nOutput files:")
    for file in output_files:
        file_path = pipeline.output_dir / file
        if file_path.exists():
            size = file_path.stat().st_size
            print(f"  ✅ {file}: {size} bytes")
        else:
            print(f"  ❌ {file}: not found")
    
    # Show transcription if available
    if pipeline.segments:
        print(f"\nTranscribed {len(pipeline.segments)} segments:")
        for seg in pipeline.segments[:5]:  # Show first 5 segments
            print(f"  [{seg.language}] {seg.text}")
        if len(pipeline.segments) > 5:
            print(f"  ... and {len(pipeline.segments) - 5} more")
    else:
        print("\n⚠️ No segments transcribed. Try speaking louder or adjusting VAD settings.")
    
    return pipeline.metrics.get('segments_transcribed', 0) > 0

if __name__ == "__main__":
    success = asyncio.run(test_whisper())
    sys.exit(0 if success else 1)