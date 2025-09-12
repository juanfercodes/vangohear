# 10 - Audio Mixing Fix & Intervention System

## Critical Issue: Correcting Audio Capture Architecture

### The Problem
The original plan's `"mic_idx:system_idx"` approach is **incorrect**. In AVFoundation:
- Format `"0:1"` means video device 0, audio device 1
- It does **NOT** mix two audio devices
- This would result in no audio or errors

## Solution 1: Aggregate Device (Recommended)

### Setup Instructions
```bash
#!/bin/bash
# scripts/setup_aggregate_device.sh

echo "🎤 Creating Aggregate Device for vangohear..."

# Use macOS Core Audio scripting to create aggregate device
osascript <<'EOF'
on run
    do shell script "
    # Create aggregate device via system_profiler and Audio MIDI Setup
    open -a 'Audio MIDI Setup'
    "
    
    display dialog "Please create an Aggregate Device:
    1. Click '+' → 'Create Aggregate Device'
    2. Name it: 'vangohear-aggregate'
    3. Check both:
       ✓ BlackHole 2ch (for system audio)
       ✓ Your microphone device
    4. Keep 'Drift Correction' enabled for BlackHole
    5. Set sample rate to 48000 Hz
    6. Close Audio MIDI Setup when done" buttons {"Done"} default button 1
end run
EOF

# Verify aggregate device exists
if system_profiler SPAudioDataType | grep -q "vangohear-aggregate"; then
    echo "✅ Aggregate device created successfully"
else
    echo "❌ Aggregate device not found. Please try again."
    exit 1
fi
```

### Updated Audio Capture
```python
# src/vangohear/audio/capture.py
import sounddevice as sd
import numpy as np
import asyncio
import subprocess
from typing import AsyncIterator, Optional, Tuple
import logging

logger = logging.getLogger(__name__)

class AudioCapture:
    """Corrected audio capture with multiple strategies"""
    
    def __init__(self, config: AudioConfig):
        self.config = config
        self.capture_method = None
        
    async def start_aggregate_device(self, device_name: str = "vangohear-aggregate") -> AsyncIterator[bytes]:
        """Capture from Aggregate Device (RECOMMENDED)"""
        try:
            # Find aggregate device
            devices = sd.query_devices()
            device_id = None
            
            for idx, dev in enumerate(devices):
                if device_name in dev['name'] and dev['max_input_channels'] > 0:
                    device_id = idx
                    break
            
            if device_id is None:
                raise ValueError(f"Aggregate device '{device_name}' not found")
            
            logger.info(f"Using Aggregate Device: {devices[device_id]['name']}")
            
            # Low-latency FFmpeg capture from aggregate
            cmd = [
                "ffmpeg",
                "-f", "avfoundation",
                "-i", f":{device_id}",  # Audio-only from aggregate
                # Low-latency flags
                "-fflags", "nobuffer",
                "-flags", "low_delay", 
                "-probesize", "32",
                "-analyzeduration", "0",
                "-thread_queue_size", "512",
                # Audio processing
                "-ar", str(self.config.sample_rate),
                "-ac", "1",  # Mono output
                "-f", "s16le",
                "-"
            ]
            
            self.process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0
            )
            
            # Stream with watchdog
            watchdog_task = asyncio.create_task(self._watchdog())
            
            try:
                while True:
                    chunk = await self.process.stdout.read(self.config.chunk_size)
                    if not chunk:
                        break
                    yield chunk
            finally:
                watchdog_task.cancel()
                
        except Exception as e:
            logger.error(f"Aggregate device capture failed: {e}")
            raise
    
    async def start_dual_input_mixing(self, 
                                     system_device: str = "BlackHole 2ch",
                                     mic_device: str = "MacBook Pro Microphone") -> AsyncIterator[bytes]:
        """Fallback: Mix two inputs with FFmpeg filter_complex"""
        
        # Find device indices
        system_idx = self._find_device_index(system_device)
        mic_idx = self._find_device_index(mic_device)
        
        cmd = [
            "ffmpeg",
            # First input: System audio
            "-f", "avfoundation",
            "-i", f":{system_idx}",
            # Second input: Microphone  
            "-f", "avfoundation", 
            "-i", f":{mic_idx}",
            # Mix both inputs
            "-filter_complex", "amix=inputs=2:duration=longest:dropout_transition=0",
            # Low-latency flags
            "-fflags", "nobuffer",
            "-flags", "low_delay",
            "-thread_queue_size", "512",
            # Output format
            "-ar", str(self.config.sample_rate),
            "-ac", "1",
            "-f", "s16le",
            "-"
        ]
        
        self.process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,  # Capture for debugging
            bufsize=0
        )
        
        # Monitor stderr for issues
        asyncio.create_task(self._monitor_stderr())
        
        async for chunk in self._read_with_watchdog():
            yield chunk
    
    def _find_device_index(self, device_name: str) -> int:
        """Find AVFoundation device index using sounddevice"""
        devices = sd.query_devices()
        for idx, dev in enumerate(devices):
            if device_name in dev['name'] and dev['max_input_channels'] > 0:
                return idx
        raise ValueError(f"Device '{device_name}' not found")
    
    async def _watchdog(self):
        """Monitor FFmpeg process health"""
        while True:
            await asyncio.sleep(1)
            if self.process and self.process.returncode is not None:
                logger.error(f"FFmpeg died with code {self.process.returncode}")
                # Attempt restart
                await self._restart_capture()
    
    async def _monitor_stderr(self):
        """Log FFmpeg stderr for debugging"""
        async for line in self.process.stderr:
            logger.debug(f"FFmpeg: {line.decode().strip()}")
```

## Solution 2: Intervention System

### Intervention Architecture
```python
# src/vangohear/interventions.py
from dataclasses import dataclass
from typing import Optional, List, Dict
from datetime import datetime
import asyncio

@dataclass
class Intervention:
    """User intervention during transcription"""
    timestamp: datetime
    type: str  # 'clarification', 'correction', 'marker', 'note'
    text: str
    segment_idx: Optional[int] = None
    
class InterventionManager:
    """Manage user interventions separate from audio stream"""
    
    def __init__(self):
        self.interventions: List[Intervention] = []
        self.listeners = []
        self.input_task = None
        
    async def start_monitoring(self):
        """Start monitoring for user input"""
        self.input_task = asyncio.create_task(self._monitor_stdin())
        
    async def _monitor_stdin(self):
        """Monitor stdin for intervention commands"""
        import sys
        import select
        
        while True:
            # Non-blocking stdin check
            if sys.stdin in select.select([sys.stdin], [], [], 0)[0]:
                line = sys.stdin.readline().strip()
                await self._process_intervention(line)
            await asyncio.sleep(0.1)
    
    async def _process_intervention(self, line: str):
        """Process intervention command"""
        if line.startswith('/'):
            parts = line.split(' ', 1)
            cmd = parts[0]
            text = parts[1] if len(parts) > 1 else ""
            
            intervention = None
            
            if cmd == '/clarify':
                # Clarification: /clarify actually said "technical term"
                intervention = Intervention(
                    timestamp=datetime.now(),
                    type='clarification',
                    text=text
                )
            elif cmd == '/correct':
                # Correction: /correct -1 should be "correct text"
                intervention = Intervention(
                    timestamp=datetime.now(),
                    type='correction',
                    text=text
                )
            elif cmd == '/mark':
                # Marker: /mark important point here
                intervention = Intervention(
                    timestamp=datetime.now(),
                    type='marker',
                    text=text or "Marker"
                )
            elif cmd == '/note':
                # Note: /note context about speaker change
                intervention = Intervention(
                    timestamp=datetime.now(),
                    type='note',
                    text=text
                )
            
            if intervention:
                self.interventions.append(intervention)
                await self._notify_listeners(intervention)
    
    async def _notify_listeners(self, intervention: Intervention):
        """Notify all listeners of new intervention"""
        for listener in self.listeners:
            await listener(intervention)
    
    def add_listener(self, callback):
        """Add intervention listener"""
        self.listeners.append(callback)
    
    def get_interventions_for_segment(self, segment_idx: int) -> List[Intervention]:
        """Get interventions related to a segment"""
        return [i for i in self.interventions 
                if i.segment_idx == segment_idx]
```

### Enhanced Session with Interventions
```python
# src/vangohear/session_enhanced.py
class EnhancedSessionManager(SessionManager):
    """Session manager with intervention support"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.intervention_manager = InterventionManager()
        
    async def start(self):
        """Start session with intervention monitoring"""
        await super().start()
        await self.intervention_manager.start_monitoring()
        
        # Listen for interventions
        self.intervention_manager.add_listener(self._handle_intervention)
    
    async def _handle_intervention(self, intervention: Intervention):
        """Handle user intervention"""
        # Find relevant segment
        if intervention.type == 'correction' and self.segments:
            # Apply to last segment by default
            intervention.segment_idx = len(self.segments) - 1
        
        # Add to session data
        if not hasattr(self.metadata, 'interventions'):
            self.metadata.interventions = []
        self.metadata.interventions.append(intervention)
        
        # Include in output
        await self._write_intervention(intervention)
    
    async def _write_intervention(self, intervention: Intervention):
        """Write intervention to output streams"""
        # Add to NDJSON stream
        if self.ndjson_writer:
            data = {
                "type": "intervention",
                "timestamp": intervention.timestamp.isoformat(),
                "intervention": asdict(intervention)
            }
            await self.ndjson_writer.write_line(json.dumps(data))
        
        # Log for visibility
        logger.info(f"[INTERVENTION] {intervention.type}: {intervention.text}")
```

## Solution 3: Proper VAD Integration

```python
# src/vangohear/audio/vad.py
import webrtcvad
import numpy as np
from collections import deque

class VoiceActivityDetector:
    """WebRTC VAD for robust voice detection"""
    
    def __init__(self, 
                 aggressiveness: int = 2,
                 sample_rate: int = 16000,
                 frame_duration: int = 30):  # 10, 20, or 30 ms
        """
        Args:
            aggressiveness: 0-3, higher = more aggressive filtering
            sample_rate: Must be 8000, 16000, 32000, or 48000
            frame_duration: Frame size in ms (10, 20, or 30)
        """
        self.vad = webrtcvad.Vad(aggressiveness)
        self.sample_rate = sample_rate
        self.frame_duration = frame_duration
        self.frame_size = int(sample_rate * frame_duration / 1000) * 2  # bytes
        
        # Buffer for incomplete frames
        self.buffer = b''
        
        # Smoothing: require N consecutive frames
        self.speech_frames = deque(maxlen=10)
        self.speech_threshold = 0.5  # 50% of frames must have speech
        
    def process_audio(self, audio_chunk: bytes) -> Tuple[bool, bytes]:
        """
        Process audio chunk and return voice activity + processed audio
        
        Returns:
            (has_speech, processed_audio)
        """
        # Add to buffer
        self.buffer += audio_chunk
        
        has_speech = False
        processed = b''
        
        # Process complete frames
        while len(self.buffer) >= self.frame_size:
            frame = self.buffer[:self.frame_size]
            self.buffer = self.buffer[self.frame_size:]
            
            # Check for speech
            is_speech = self.vad.is_speech(frame, self.sample_rate)
            self.speech_frames.append(is_speech)
            
            # Calculate rolling speech ratio
            if len(self.speech_frames) == self.speech_frames.maxlen:
                speech_ratio = sum(self.speech_frames) / len(self.speech_frames)
                has_speech = speech_ratio >= self.speech_threshold
            
            if has_speech:
                processed += frame
        
        return has_speech, processed
```

## Corrected Pipeline with Backpressure

```python
# src/vangohear/pipeline_enhanced.py
class EnhancedPipeline:
    """Pipeline with proper audio mixing, VAD, and backpressure"""
    
    def __init__(self, config: PipelineConfig):
        self.config = config
        self.vad = VoiceActivityDetector(aggressiveness=2)
        
        # Bounded queue for backpressure
        self.audio_queue = asyncio.Queue(maxsize=100)
        self.metrics = {
            "dropped_chunks": 0,
            "processed_chunks": 0,
            "queue_depth": []
        }
        
    async def run(self):
        """Run with proper error handling and cancellation"""
        async with asyncio.TaskGroup() as tg:
            # Start all components
            tg.create_task(self._audio_producer())
            tg.create_task(self._audio_consumer())
            tg.create_task(self._metrics_reporter())
            
            # Handle signals
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, self._signal_handler)
    
    async def _audio_producer(self):
        """Produce audio with backpressure handling"""
        audio = AudioCapture(self.config.audio)
        
        # Try aggregate device first, fall back to dual-input
        try:
            stream = audio.start_aggregate_device()
        except Exception as e:
            logger.warning(f"Aggregate device failed: {e}, using dual-input mixing")
            stream = audio.start_dual_input_mixing()
        
        async for chunk in stream:
            # Apply VAD
            has_speech, processed = self.vad.process_audio(chunk)
            
            if has_speech or self.config.include_silence:
                # Try to queue with backpressure
                try:
                    self.audio_queue.put_nowait(processed)
                    self.metrics["processed_chunks"] += 1
                except asyncio.QueueFull:
                    self.metrics["dropped_chunks"] += 1
                    logger.warning("Audio queue full, dropping chunk")
    
    async def _audio_consumer(self):
        """Consume audio and send to STT"""
        while True:
            chunk = await self.audio_queue.get()
            
            # Track queue depth
            self.metrics["queue_depth"].append(self.audio_queue.qsize())
            
            # Process with STT
            async for segment in self.stt.process_audio(chunk):
                await self.session.add_segment(segment)
```

## Testing the Corrected Implementation

```bash
# Test aggregate device
vangohear doctor --test-aggregate

# Test dual-input mixing
vangohear doctor --test-mixing

# Test with VAD
vangohear start --session "Test" --vad --vad-aggressiveness 2

# Test interventions
vangohear start --session "Meeting" --enable-interventions
# Then during recording:
# /mark Important decision point
# /correct -1 should be "technical term"
# /note Speaker changed to John
```

## Next Steps

1. **Immediate (P1)**:
   - Implement aggregate device setup script
   - Fix audio capture with proper mixing
   - Add WebRTC VAD
   - Add intervention system

2. **Short-term (P2)**:
   - Add FFmpeg watchdog with auto-restart
   - Implement bounded queues with metrics
   - Add idempotency to webhooks
   - Switch to Pydantic v2 for configs

3. **Medium-term (P3)**:
   - Native Swift helper for audio capture
   - SQLite persistence for long sessions
   - Disk-backed webhook queue
   - Property-based testing

---
**Status**: 🔴 Critical Fix Required
**Estimated Time**: 2-3 days for P1 fixes
**Dependencies**: sounddevice, webrtcvad, pydantic[v2]