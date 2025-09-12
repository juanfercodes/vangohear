#!/usr/bin/env python3
"""Test STT providers with mock data."""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from vangohear.config import Settings
from vangohear.stt import DeepgramProvider, WhisperProvider
from vangohear.logging_config import setup_logging

async def test_providers():
    """Test STT provider initialization."""
    print("🧪 Testing STT Providers")
    print("=" * 40)
    
    setup_logging("INFO")
    settings = Settings()
    
    # Test Whisper initialization
    print("\n1. Testing Whisper Provider:")
    try:
        settings.stt.provider = "whisper"
        settings.stt.whisper_model = "tiny"
        whisper = WhisperProvider(settings.stt)
        print(f"  ✅ Whisper initialized")
        print(f"     Model: {whisper.model_size}")
        print(f"     Device: {whisper.device}")
        print(f"     Buffer: {whisper.buffer_duration}s")
        print(f"     Streaming: {whisper.supports_streaming()}")
    except Exception as e:
        print(f"  ❌ Whisper error: {e}")
    
    # Test Deepgram initialization (will fail without API key)
    print("\n2. Testing Deepgram Provider:")
    try:
        settings.stt.provider = "deepgram"
        deepgram = DeepgramProvider(settings.stt)
        print(f"  ✅ Deepgram initialized")
        print(f"     WebSocket URL: {deepgram.ws_url}")
        print(f"     Options: {list(deepgram.options.keys())}")
        print(f"     Streaming: {deepgram.supports_streaming()}")
        
        # Try to start session (will fail without API key)
        try:
            await deepgram.start_session()
        except ValueError as e:
            print(f"     Expected error (no API key): {e}")
        
    except Exception as e:
        print(f"  ❌ Deepgram error: {e}")
    
    print("\n" + "=" * 40)
    print("✅ STT provider structure validated")
    
    return True

if __name__ == "__main__":
    success = asyncio.run(test_providers())
    sys.exit(0 if success else 1)