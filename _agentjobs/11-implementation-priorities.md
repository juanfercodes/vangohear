# 11 - Implementation Priorities & Fixes

## Priority Matrix Based on Feedback

### 🔴 P0: Critical Blockers (Day 1-2)
Must fix before ANY audio capture will work properly.

#### 1. Audio Mixing Architecture
```python
# WRONG (from original plan) - This will NOT work
device = "1:0"  # This means video:audio, not mic:system

# CORRECT Option A: Aggregate Device
device = ":vangohear-aggregate"  # Single pre-mixed input

# CORRECT Option B: Dual FFmpeg inputs with mixing
cmd = [
    "ffmpeg",
    "-f", "avfoundation", "-i", ":BlackHole 2ch",      # System
    "-f", "avfoundation", "-i", ":MacBook Pro Microphone",  # Mic
    "-filter_complex", "amix=inputs=2:duration=longest",
    "-ar", "16000", "-ac", "1", "-f", "s16le", "-"
]
```

#### 2. Device Discovery Fix
```python
# Use sounddevice instead of parsing FFmpeg stderr
import sounddevice as sd

def list_audio_devices():
    devices = sd.query_devices()
    audio_inputs = [
        {
            "id": idx,
            "name": dev['name'],
            "channels": dev['max_input_channels']
        }
        for idx, dev in enumerate(devices)
        if dev['max_input_channels'] > 0
    ]
    return audio_inputs
```

### 🟡 P1: Core Reliability (Day 3-4)

#### 3. WebRTC VAD Implementation
```python
# requirements.txt addition
webrtcvad>=2.0.10

# Replace amplitude threshold with proper VAD
import webrtcvad

class AudioProcessor:
    def __init__(self):
        self.vad = webrtcvad.Vad(2)  # Aggressiveness 0-3
        
    def has_speech(self, frame: bytes, sample_rate: int = 16000) -> bool:
        # Frame must be 10, 20, or 30ms
        return self.vad.is_speech(frame, sample_rate)
```

#### 4. FFmpeg Low-Latency Flags
```python
low_latency_flags = [
    "-fflags", "nobuffer",
    "-flags", "low_delay",
    "-probesize", "32",
    "-analyzeduration", "0",
    "-thread_queue_size", "512",
    "-sync", "ext"  # External sync for real-time
]
```

#### 5. Backpressure & Metrics
```python
class PipelineMetrics:
    def __init__(self):
        self.audio_queue = asyncio.Queue(maxsize=50)
        self.stats = {
            "dropped_frames": 0,
            "processed_frames": 0,
            "avg_queue_depth": 0,
            "max_queue_depth": 0
        }
    
    async def add_frame(self, frame: bytes):
        try:
            self.audio_queue.put_nowait(frame)
            self.stats["processed_frames"] += 1
        except asyncio.QueueFull:
            self.stats["dropped_frames"] += 1
            # Log but continue
```

### 🟢 P2: Configuration & Models (Day 5)

#### 6. Pydantic V2 Migration
```python
# src/vangohear/models_v2.py
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List
from datetime import datetime

class AudioConfig(BaseModel):
    model_config = ConfigDict(validate_assignment=True)
    
    sample_rate: int = Field(16000, ge=8000, le=48000)
    channels: int = Field(1, ge=1, le=2)
    chunk_duration: float = Field(0.1, gt=0, le=1.0)
    use_vad: bool = True
    vad_aggressiveness: int = Field(2, ge=0, le=3)
    
class STTConfig(BaseModel):
    provider: Literal["deepgram", "whisper"]
    language: Literal["auto", "es", "en"] = "auto"
    api_key: Optional[SecretStr] = None
    
    # Provider-specific
    whisper_model: str = "base"
    whisper_buffer: float = Field(2.0, ge=0.5, le=10.0)
    deepgram_endpointing: bool = True
```

#### 7. Configuration Loading
```python
# Use pydantic-settings for env var support
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    deepgram_api_key: Optional[str] = Field(None, env="DEEPGRAM_API_KEY")
    output_dir: Path = Field(Path("sessions"), env="VANGOHEAR_OUTPUT_DIR")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
```

### 🔵 P3: Webhook Hardening (Day 6)

#### 8. Idempotency & Reliability
```python
@dataclass
class WebhookSegment:
    idempotency_key: str  # f"{session_id}:{segment_idx}"
    retry_count: int = 0
    last_attempt: Optional[datetime] = None
    
class ReliableWebhookClient:
    def __init__(self):
        self.sent_keys = set()  # Track delivered
        self.retry_queue = asyncio.Queue()
        self.max_concurrent = 5
        
    async def send_with_idempotency(self, segment: WebhookSegment):
        if segment.idempotency_key in self.sent_keys:
            return  # Already delivered
        
        # Jittered exponential backoff
        delay = (2 ** segment.retry_count) + random.uniform(0, 1)
        await asyncio.sleep(min(delay, 30))
        
        async with self.semaphore:  # Limit concurrency
            response = await self._send(segment)
            if response.is_success:
                self.sent_keys.add(segment.idempotency_key)
```

#### 9. Disk-Backed Queue (Optional)
```python
# For offline resilience
import sqlite3

class PersistentWebhookQueue:
    def __init__(self, db_path: Path = Path("webhooks.db")):
        self.conn = sqlite3.connect(db_path)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS webhook_queue (
                id INTEGER PRIMARY KEY,
                idempotency_key TEXT UNIQUE,
                payload TEXT,
                retry_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
    
    async def enqueue(self, payload: dict):
        self.conn.execute(
            "INSERT OR IGNORE INTO webhook_queue (idempotency_key, payload) VALUES (?, ?)",
            (payload["idempotency_key"], json.dumps(payload))
        )
```

### ⚡ P4: Performance & Clarity (Day 7)

#### 10. Whisper Expectations
```python
# CLI help text update
@click.option('--provider',
    help="""STT provider:
    - deepgram: Real-time streaming (<500ms latency)
    - whisper: Near-real-time local (2-5s latency)""")

# Make buffer configurable
@click.option('--whisper-buffer', 
    default=2.0,
    help="Whisper buffer duration in seconds (smaller = lower latency, higher CPU)")
```

#### 11. Graceful Shutdown
```python
class GracefulPipeline:
    def __init__(self):
        self.tasks = []
        self.shutdown_event = asyncio.Event()
        
    async def run(self):
        # Register signal handlers
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda s, f: asyncio.create_task(self.shutdown()))
        
        try:
            async with asyncio.TaskGroup() as tg:
                self.tasks = [
                    tg.create_task(self._audio_capture()),
                    tg.create_task(self._stt_processing()),
                    tg.create_task(self._serialization())
                ]
        except ExceptionGroup as eg:
            # Handle gracefully
            for e in eg.exceptions:
                if not isinstance(e, asyncio.CancelledError):
                    logger.error(f"Pipeline error: {e}")
        finally:
            await self._finalize_session()
    
    async def shutdown(self):
        logger.info("Graceful shutdown initiated...")
        self.shutdown_event.set()
        # Cancel tasks gracefully
        for task in self.tasks:
            task.cancel()
```

### 🧪 P5: Testing Improvements (Day 8)

#### 12. Platform-Specific Test Markers
```python
# tests/conftest.py
import pytest
import platform

def pytest_configure(config):
    config.addinivalue_line(
        "markers", "macos_only: mark test to run only on macOS"
    )

def pytest_collection_modifyitems(config, items):
    if platform.system() != "Darwin":
        skip_macos = pytest.mark.skip(reason="requires macOS")
        for item in items:
            if "macos_only" in item.keywords:
                item.add_marker(skip_macos)
```

#### 13. Property-Based Testing
```python
# tests/test_serializers_property.py
from hypothesis import given, strategies as st

@given(
    text=st.text(min_size=0, max_size=1000),
    confidence=st.floats(min_value=0.0, max_value=1.0)
)
def test_segment_serialization(text, confidence):
    segment = Segment(
        idx=1,
        text=text,
        confidence=confidence,
        start="00:00:00.000",
        end="00:00:01.000"
    )
    
    # Should handle any valid text
    serialized = segment.to_yaml()
    assert isinstance(serialized, str)
    
    # Should round-trip
    deserialized = Segment.from_yaml(serialized)
    assert deserialized.text == text
```

## Implementation Schedule

### Week 1: Foundation
- **Day 1-2**: Fix audio mixing (P0)
- **Day 3-4**: Add VAD, FFmpeg flags, backpressure (P1)
- **Day 5**: Migrate to Pydantic v2 (P2)

### Week 2: Reliability
- **Day 6**: Webhook hardening (P3)
- **Day 7**: Performance optimizations (P4)
- **Day 8**: Testing improvements (P5)

### Week 3: Polish
- **Day 9-10**: Integration testing
- **Day 11-12**: Documentation updates
- **Day 13-14**: Release preparation

## Updated Dependencies

```toml
# pyproject.toml
[project]
dependencies = [
    # Core
    "click>=8.1.0",
    "pydantic>=2.5.0",
    "pydantic-settings>=2.0.0",
    "python-dotenv>=1.0",
    
    # Audio
    "sounddevice>=0.4.6",  # For device discovery
    "webrtcvad>=2.0.10",   # For VAD
    "numpy>=1.24",
    
    # Async
    "httpx>=0.25.0",
    "aiofiles>=23.0",
    
    # STT
    "deepgram-sdk>=3.0",
    "faster-whisper>=1.0",
    
    # Output
    "pyyaml>=6.0",
    "rich>=13.0",
    
    # Optional
    "persist-queue>=0.8",  # For webhook queue
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "pytest-asyncio>=0.21",
    "hypothesis>=6.0",  # Property testing
    "pytest-cov>=4.0",
    "black>=23.0",
    "ruff>=0.1",
    "mypy>=1.0",
    "pre-commit>=3.0",
]
```

## Success Criteria

### Functional
- ✅ Audio capture works with aggregate OR dual-input
- ✅ VAD reduces silence in transcript
- ✅ Webhooks deliver with idempotency
- ✅ Graceful shutdown preserves data

### Performance
- ✅ Deepgram latency < 1s
- ✅ Whisper latency < 5s  
- ✅ Memory < 200MB baseline
- ✅ CPU < 15% idle, < 40% active

### Quality
- ✅ No data loss on Ctrl+C
- ✅ Dropped frames tracked and logged
- ✅ All configs validated at startup
- ✅ Tests pass on macOS CI

---
**Status**: 🚀 Ready for Corrected Implementation
**Total Timeline**: 2 weeks to stable MVP
**Critical Path**: Audio mixing (P0) → VAD (P1) → Config (P2)