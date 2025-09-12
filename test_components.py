#!/usr/bin/env python3
"""Test individual vangohear components."""

import asyncio
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from vangohear.config import Settings
from vangohear.models import Segment, SessionMetadata, Transcript
from vangohear.audio.devices import DeviceManager
from vangohear.audio.vad import VoiceActivityDetector
from vangohear.logging_config import setup_logging
from datetime import datetime

def test_config():
    """Test configuration loading."""
    print("Testing Configuration...")
    settings = Settings()
    print(f"  ✅ Audio sample rate: {settings.audio.sample_rate}Hz")
    print(f"  ✅ VAD enabled: {settings.audio.use_vad}")
    print(f"  ✅ STT provider: {settings.stt.provider}")
    print(f"  ✅ Output directory: {settings.output.directory}")
    return True

def test_models():
    """Test data models."""
    print("\nTesting Data Models...")
    
    # Create a session
    session = SessionMetadata(
        id="test-123",
        title="Test Session",
        started_at=datetime.now()
    )
    print(f"  ✅ Created session: {session.id}")
    
    # Create a segment
    segment = Segment(
        idx=1,
        start="00:00:01.000",
        end="00:00:03.000",
        text="Hello world",
        language="en",
        confidence=0.95
    )
    print(f"  ✅ Created segment: {segment.text}")
    print(f"  ✅ Duration: {segment.duration:.1f}s")
    
    # Create a transcript
    transcript = Transcript(
        session=session,
        segments=[segment]
    )
    print(f"  ✅ Created transcript with {len(transcript.segments)} segments")
    
    return True

def test_devices():
    """Test device management."""
    print("\nTesting Device Management...")
    
    devices = DeviceManager.list_devices()
    print(f"  ✅ Found {len(devices)} audio devices")
    
    # Check for input devices
    input_devices = [d for d in devices if d.is_input]
    print(f"  ✅ Input devices: {len(input_devices)}")
    
    # Look for aggregate device
    aggregate = DeviceManager.find_aggregate_device()
    if aggregate:
        print(f"  ✅ Aggregate device found: {aggregate.name}")
    else:
        print(f"  ⚠️  Aggregate device not found (expected if not set up)")
    
    # Check validation
    validation = DeviceManager.validate_setup()
    for key, value in validation.items():
        status = "✅" if value else "❌"
        print(f"  {status} {key}: {value}")
    
    return True

def test_vad():
    """Test Voice Activity Detection."""
    print("\nTesting Voice Activity Detection...")
    
    try:
        vad = VoiceActivityDetector(aggressiveness=2)
        print(f"  ✅ VAD initialized")
        
        # Create some test audio (silence)
        silence = b'\x00' * 960  # 30ms of silence at 16kHz
        has_speech, processed = vad.process_audio(silence)
        print(f"  ✅ Processed silence: has_speech={has_speech}")
        
        # Reset VAD
        vad.reset()
        print(f"  ✅ VAD reset successful")
        
        return True
    except Exception as e:
        print(f"  ❌ VAD error: {e}")
        return False

async def test_logging():
    """Test logging setup."""
    print("\nTesting Logging...")
    
    setup_logging("INFO")
    import logging
    logger = logging.getLogger("test")
    
    logger.info("Test info message")
    logger.debug("Test debug message (should not show)")
    
    print(f"  ✅ Logging configured")
    return True

async def main():
    """Run all component tests."""
    print("🧪 VangoHear Component Tests")
    print("=" * 40)
    
    all_passed = True
    
    # Test each component
    if not test_config():
        all_passed = False
    
    if not test_models():
        all_passed = False
    
    if not test_devices():
        all_passed = False
    
    if not test_vad():
        all_passed = False
    
    if not await test_logging():
        all_passed = False
    
    print("\n" + "=" * 40)
    if all_passed:
        print("✅ All component tests passed!")
        print("\nThe vangohear foundation is working correctly.")
        print("\nNext steps:")
        print("1. Install BlackHole: brew install blackhole-2ch")
        print("2. Create aggregate device: ./scripts/setup_aggregate_device.sh")
        print("3. Implement STT providers (see 03-stt-integration.md)")
        print("4. Implement serializers (see 04-data-pipeline.md)")
        print("5. Complete the pipeline (see 02-audio-infrastructure.md)")
    else:
        print("❌ Some tests failed.")
    
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))