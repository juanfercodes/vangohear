# 02 - Audio Infrastructure

## Overview
Core audio capture system using FFmpeg + BlackHole for system and microphone audio on macOS.

## Prerequisites

### 1. Install BlackHole (2ch)
```bash
# Download from: https://existential.audio/blackhole/
# Or via Homebrew
brew install blackhole-2ch

# Verify installation
system_profiler SPAudioDataType | grep BlackHole
```

### 2. Install FFmpeg
```bash
# Via Homebrew
brew install ffmpeg

# Verify with audio support
ffmpeg -f avfoundation -list_devices true -i ""
```

### 3. Configure Audio MIDI Setup
```bash
# Open Audio MIDI Setup
open -a "Audio MIDI Setup"

# Create Multi-Output Device:
# 1. Click "+" → "Create Multi-Output Device"
# 2. Check: BlackHole 2ch + Built-in Output
# 3. Name it: "vangohear-output"
# 4. Set as default output for system audio capture
```

## Implementation

### Audio Capture Module
```python
# src/vangohear/audio/capture.py
import asyncio
import subprocess
import logging
from typing import AsyncIterator, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class AudioConfig:
    """Audio capture configuration"""
    sample_rate: int = 16000
    channels: int = 1
    format: str = "s16le"  # 16-bit PCM
    chunk_duration: float = 0.1  # 100ms chunks
    
    @property
    def chunk_size(self) -> int:
        """Calculate chunk size in bytes"""
        bytes_per_sample = 2  # 16-bit
        return int(self.sample_rate * self.chunk_duration * 
                   self.channels * bytes_per_sample)

class AudioCapture:
    """FFmpeg-based audio capture"""
    
    def __init__(self, config: AudioConfig):
        self.config = config
        self.process: Optional[subprocess.Popen] = None
        
    async def start(self, input_device: str = ":BlackHole 2ch") -> AsyncIterator[bytes]:
        """Start audio capture and yield chunks"""
        cmd = [
            "ffmpeg",
            "-f", "avfoundation",
            "-i", input_device,
            "-f", self.config.format,
            "-ar", str(self.config.sample_rate),
            "-ac", str(self.config.channels),
            "-"
        ]
        
        self.process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0
        )
        
        logger.info(f"Started audio capture: {input_device}")
        
        try:
            while True:
                chunk = await self.process.stdout.read(self.config.chunk_size)
                if not chunk:
                    break
                yield chunk
        finally:
            await self.stop()
    
    async def stop(self):
        """Stop audio capture"""
        if self.process:
            self.process.terminate()
            await self.process.wait()
            logger.info("Stopped audio capture")
```

### Device Management
```python
# src/vangohear/audio/devices.py
import subprocess
import re
from typing import List, Dict, Tuple
from dataclasses import dataclass

@dataclass
class AudioDevice:
    """Audio device information"""
    index: int
    name: str
    type: str  # "audio" or "video"
    
class DeviceManager:
    """Manage audio input devices"""
    
    @staticmethod
    def list_devices() -> Tuple[List[AudioDevice], List[AudioDevice]]:
        """List available audio and video devices"""
        result = subprocess.run(
            ["ffmpeg", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
            capture_output=True,
            text=True
        )
        
        audio_devices = []
        video_devices = []
        
        # Parse FFmpeg output
        for line in result.stderr.split('\n'):
            audio_match = re.search(r'\[(\d+)\] (.+) \(audio\)', line)
            if audio_match:
                audio_devices.append(AudioDevice(
                    index=int(audio_match.group(1)),
                    name=audio_match.group(2),
                    type="audio"
                ))
            
            video_match = re.search(r'\[(\d+)\] (.+) \(video\)', line)
            if video_match:
                video_devices.append(AudioDevice(
                    index=int(video_match.group(1)),
                    name=video_match.group(2),
                    type="video"
                ))
        
        return audio_devices, video_devices
    
    @staticmethod
    def get_composite_device(system: str = "BlackHole 2ch", 
                           mic: str = "MacBook Pro Microphone") -> str:
        """Create composite device string for FFmpeg"""
        audio_devs, _ = DeviceManager.list_devices()
        
        system_idx = None
        mic_idx = None
        
        for dev in audio_devs:
            if system in dev.name:
                system_idx = dev.index
            if mic in dev.name:
                mic_idx = dev.index
        
        if system_idx is not None and mic_idx is not None:
            # FFmpeg composite input format
            return f"{mic_idx}:{system_idx}"
        elif system_idx is not None:
            return f":{system_idx}"
        elif mic_idx is not None:
            return f"{mic_idx}:"
        else:
            return ":0"  # Default device
```

### Audio Pipeline Manager
```python
# src/vangohear/audio/pipeline.py
import asyncio
import numpy as np
from typing import AsyncIterator, Optional, Callable
from collections import deque
import logging

logger = logging.getLogger(__name__)

class AudioPipeline:
    """Manage audio flow from capture to STT"""
    
    def __init__(self, buffer_size: int = 10):
        self.buffer = deque(maxlen=buffer_size)
        self.listeners: List[Callable] = []
        self.stats = {
            "chunks_processed": 0,
            "bytes_processed": 0,
            "dropped_chunks": 0
        }
    
    async def process_stream(self, 
                            audio_stream: AsyncIterator[bytes],
                            stt_callback: Callable) -> None:
        """Process audio stream with STT callback"""
        async for chunk in audio_stream:
            # Convert bytes to numpy array
            audio_data = np.frombuffer(chunk, dtype=np.int16)
            
            # Simple volume detection
            volume = np.abs(audio_data).mean()
            
            # Skip silence (optional)
            if volume < 100:  # Threshold
                continue
            
            # Buffer management
            if len(self.buffer) >= self.buffer.maxlen:
                self.stats["dropped_chunks"] += 1
                logger.warning("Audio buffer full, dropping chunk")
            
            self.buffer.append(chunk)
            self.stats["chunks_processed"] += 1
            self.stats["bytes_processed"] += len(chunk)
            
            # Process with STT
            await stt_callback(chunk)
    
    def get_stats(self) -> Dict:
        """Get pipeline statistics"""
        return self.stats.copy()
```

## Testing Strategy

### 1. Test Audio Capture
```python
# tests/test_audio_capture.py
import asyncio
import pytest
from vangohear.audio.capture import AudioCapture, AudioConfig

@pytest.mark.asyncio
async def test_audio_capture():
    """Test basic audio capture"""
    config = AudioConfig(chunk_duration=0.1)
    capture = AudioCapture(config)
    
    chunks = []
    async for chunk in capture.start(":0"):  # Default device
        chunks.append(chunk)
        if len(chunks) >= 10:  # Capture 1 second
            break
    
    assert len(chunks) == 10
    assert all(len(c) == config.chunk_size for c in chunks)
```

### 2. Manual Device Test Script
```python
# scripts/test_devices.py
#!/usr/bin/env python3
"""Test audio device detection and capture"""

import asyncio
from vangohear.audio.devices import DeviceManager
from vangohear.audio.capture import AudioCapture, AudioConfig

def main():
    # List devices
    print("Available Audio Devices:")
    audio_devs, _ = DeviceManager.list_devices()
    for dev in audio_devs:
        print(f"  [{dev.index}] {dev.name}")
    
    # Test capture from each device
    for dev in audio_devs:
        print(f"\nTesting device: {dev.name}")
        try:
            asyncio.run(test_device(f":{dev.index}"))
            print("  ✓ Success")
        except Exception as e:
            print(f"  ✗ Failed: {e}")

async def test_device(device: str):
    config = AudioConfig()
    capture = AudioCapture(config)
    
    chunks = 0
    async for chunk in capture.start(device):
        chunks += 1
        if chunks >= 5:
            break

if __name__ == "__main__":
    main()
```

## Troubleshooting

### Common Issues

#### 1. BlackHole Not Detected
```bash
# Check CoreAudio permissions
tccutil reset Microphone
# Restart CoreAudio
sudo killall coreaudiod
```

#### 2. FFmpeg Permission Denied
```bash
# Grant microphone access
# System Preferences → Security & Privacy → Microphone → Terminal
```

#### 3. Audio Sync Issues
```python
# Adjust buffer sizes in AudioConfig
config = AudioConfig(
    chunk_duration=0.05,  # Smaller chunks
    sample_rate=48000     # Match system rate
)
```

#### 4. High CPU Usage
```python
# Optimize FFmpeg parameters
cmd = [
    "ffmpeg",
    "-thread_queue_size", "512",  # Larger queue
    "-f", "avfoundation",
    "-i", device,
    "-af", "aresample=async=1",   # Async resampling
    # ... rest of parameters
]
```

## Performance Optimization

### Buffer Management
- Use ring buffers for zero-copy operations
- Implement backpressure for STT delays
- Monitor and log dropped chunks

### Resource Usage
- Target < 10% CPU on M1 Mac
- Memory < 100MB for audio pipeline
- Disk I/O minimal (streaming only)

## Next Steps
1. Implement core audio modules
2. Test with various audio sources
3. Benchmark performance metrics
4. Move to `03-stt-integration.md`

---
**Status**: 🔵 Ready for Implementation
**Dependencies**: FFmpeg, BlackHole 2ch
**Estimated Time**: 2-3 days