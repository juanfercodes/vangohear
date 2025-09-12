#!/usr/bin/env python3
"""Quick test to verify vangohear setup."""

import sys
import os

# Add src to path for testing
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

def test_imports():
    """Test that all modules can be imported."""
    print("Testing imports...")
    
    try:
        import vangohear
        print(f"✅ vangohear v{vangohear.__version__}")
        
        from vangohear.config import Settings
        print("✅ Config module")
        
        from vangohear.models import Segment, SessionMetadata
        print("✅ Models module")
        
        from vangohear.audio.devices import DeviceManager
        print("✅ Audio devices module")
        
        from vangohear.audio.capture import AudioCapture
        print("✅ Audio capture module")
        
        from vangohear.cli.commands import cli
        print("✅ CLI module")
        
        print("\n✨ All imports successful!")
        return True
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return False

def test_device_listing():
    """Test audio device detection."""
    print("\nTesting device detection...")
    
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        
        print(f"Found {len(devices)} audio devices:")
        for idx, dev in enumerate(devices):
            if dev['max_input_channels'] > 0:
                print(f"  [{idx}] {dev['name']} ({dev['max_input_channels']} channels)")
        
        return True
        
    except Exception as e:
        print(f"❌ Device detection error: {e}")
        print("  Make sure sounddevice is installed: pip install sounddevice")
        return False

def test_config():
    """Test configuration loading."""
    print("\nTesting configuration...")
    
    try:
        from vangohear.config import Settings
        
        settings = Settings()
        print(f"✅ Default settings loaded")
        print(f"  Audio sample rate: {settings.audio.sample_rate}Hz")
        print(f"  STT provider: {settings.stt.provider}")
        print(f"  Output directory: {settings.output.directory}")
        
        return True
        
    except Exception as e:
        print(f"❌ Config error: {e}")
        return False

def main():
    """Run all tests."""
    print("🧪 VangoHear Setup Test")
    print("=" * 40)
    
    all_passed = True
    
    if not test_imports():
        all_passed = False
    
    if not test_device_listing():
        all_passed = False
    
    if not test_config():
        all_passed = False
    
    print("\n" + "=" * 40)
    if all_passed:
        print("✅ All tests passed! VangoHear is ready to use.")
        print("\nNext steps:")
        print("1. Run: ./scripts/setup_aggregate_device.sh")
        print("2. Test: vangohear doctor")
        print("3. Start: vangohear start --session 'Test'")
    else:
        print("❌ Some tests failed. Please check the errors above.")
        print("\nTry installing dependencies:")
        print("  pip install -e .[all]")
    
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())