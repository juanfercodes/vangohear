# 07 - Testing Strategy

## Overview
Comprehensive testing approach covering unit tests, integration tests, and end-to-end scenarios.

## Test Structure

```
tests/
├── conftest.py              # Pytest fixtures
├── fixtures/                # Test data
│   ├── audio/
│   │   ├── sample_es.wav   # Spanish audio
│   │   ├── sample_en.wav   # English audio
│   │   └── silence.wav     # Silence test
│   └── transcripts/
│       ├── expected_es.yaml
│       └── expected_en.yaml
├── unit/
│   ├── test_audio_capture.py
│   ├── test_stt_providers.py
│   ├── test_serializers.py
│   └── test_webhooks.py
├── integration/
│   ├── test_pipeline.py
│   ├── test_session_manager.py
│   └── test_cli.py
└── e2e/
    ├── test_full_workflow.py
    └── test_platform_integration.py
```

## Test Fixtures

```python
# tests/conftest.py
import pytest
import asyncio
from pathlib import Path
import tempfile
import shutil
from unittest.mock import Mock, AsyncMock

from vangohear.audio.capture import AudioConfig
from vangohear.stt.base import STTConfig, Language, STTProvider
from vangohear.models import SessionMetadata, Segment

@pytest.fixture
def audio_config():
    """Standard audio configuration"""
    return AudioConfig(
        sample_rate=16000,
        channels=1,
        chunk_duration=0.1
    )

@pytest.fixture
def temp_output_dir():
    """Temporary output directory"""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    shutil.rmtree(temp_dir)

@pytest.fixture
def sample_audio_file():
    """Path to sample audio file"""
    return Path(__file__).parent / "fixtures" / "audio" / "sample_en.wav"

@pytest.fixture
def mock_stt_provider():
    """Mock STT provider for testing"""
    provider = AsyncMock()
    provider.connect = AsyncMock()
    provider.disconnect = AsyncMock()
    provider.process_audio = AsyncMock(return_value=AsyncMock())
    return provider

@pytest.fixture
def sample_segments():
    """Sample transcript segments"""
    return [
        Segment(
            idx=1,
            start="00:00:01.000",
            end="00:00:03.000",
            text="Hello everyone",
            language="en",
            confidence=0.95
        ),
        Segment(
            idx=2,
            start="00:00:03.500",
            end="00:00:06.000",
            text="Hola a todos",
            language="es",
            confidence=0.92
        )
    ]

@pytest.fixture
def event_loop():
    """Create event loop for async tests"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()
```

## Unit Tests

### Audio Capture Tests
```python
# tests/unit/test_audio_capture.py
import pytest
import asyncio
from unittest.mock import patch, MagicMock

from vangohear.audio.capture import AudioCapture, AudioConfig
from vangohear.audio.devices import DeviceManager

class TestAudioCapture:
    """Test audio capture functionality"""
    
    @pytest.mark.asyncio
    async def test_audio_capture_init(self, audio_config):
        """Test audio capture initialization"""
        capture = AudioCapture(audio_config)
        assert capture.config == audio_config
        assert capture.process is None
    
    @pytest.mark.asyncio
    async def test_chunk_size_calculation(self, audio_config):
        """Test audio chunk size calculation"""
        # 16000 Hz * 0.1s * 1 channel * 2 bytes = 3200 bytes
        assert audio_config.chunk_size == 3200
    
    @pytest.mark.asyncio
    @patch('asyncio.create_subprocess_exec')
    async def test_start_capture(self, mock_subprocess, audio_config):
        """Test starting audio capture"""
        # Mock subprocess
        mock_process = MagicMock()
        mock_process.stdout.read = AsyncMock(return_value=b'\x00' * 3200)
        mock_subprocess.return_value = mock_process
        
        capture = AudioCapture(audio_config)
        chunks = []
        
        async for chunk in capture.start(":0"):
            chunks.append(chunk)
            if len(chunks) >= 5:
                break
        
        assert len(chunks) == 5
        assert all(len(c) == 3200 for c in chunks)

class TestDeviceManager:
    """Test audio device management"""
    
    @patch('subprocess.run')
    def test_list_devices(self, mock_run):
        """Test device listing"""
        mock_run.return_value.stderr = """
        [AVFoundation] AVFoundation video devices:
        [0] FaceTime HD Camera
        [AVFoundation] AVFoundation audio devices:
        [0] BlackHole 2ch
        [1] MacBook Pro Microphone
        """
        
        audio_devs, video_devs = DeviceManager.list_devices()
        
        assert len(audio_devs) == 2
        assert audio_devs[0].name == "BlackHole 2ch"
        assert audio_devs[1].name == "MacBook Pro Microphone"
    
    def test_composite_device(self):
        """Test composite device string generation"""
        with patch.object(DeviceManager, 'list_devices') as mock_list:
            from vangohear.audio.devices import AudioDevice
            
            mock_list.return_value = ([
                AudioDevice(0, "BlackHole 2ch", "audio"),
                AudioDevice(1, "MacBook Pro Microphone", "audio")
            ], [])
            
            device = DeviceManager.get_composite_device()
            assert device == "1:0"  # mic:system
```

### STT Provider Tests
```python
# tests/unit/test_stt_providers.py
import pytest
from unittest.mock import patch, AsyncMock, MagicMock

from vangohear.stt.factory import STTFactory
from vangohear.stt.base import STTConfig, STTProvider, Language, TranscriptSegment
from vangohear.stt.whisper import WhisperSTT

class TestSTTFactory:
    """Test STT factory"""
    
    def test_create_deepgram(self):
        """Test creating Deepgram provider"""
        config = STTConfig(
            provider=STTProvider.DEEPGRAM,
            language=Language.AUTO
        )
        
        with patch.dict('os.environ', {'DEEPGRAM_API_KEY': 'test-key'}):
            provider = STTFactory.create(config)
            assert provider.__class__.__name__ == "DeepgramSTT"
    
    def test_create_whisper(self):
        """Test creating Whisper provider"""
        config = STTConfig(
            provider=STTProvider.WHISPER,
            model="tiny"
        )
        
        provider = STTFactory.create(config)
        assert isinstance(provider, WhisperSTT)
    
    def test_invalid_provider(self):
        """Test invalid provider raises error"""
        config = STTConfig(provider="invalid")
        
        with pytest.raises(ValueError):
            STTFactory.create(config)

class TestWhisperSTT:
    """Test Whisper STT provider"""
    
    @pytest.mark.asyncio
    @patch('faster_whisper.WhisperModel')
    async def test_whisper_connect(self, mock_model):
        """Test Whisper model loading"""
        config = STTConfig(
            provider=STTProvider.WHISPER,
            model="tiny"
        )
        
        stt = WhisperSTT(config)
        await stt.connect()
        
        mock_model.assert_called_once_with(
            "tiny",
            device="auto",
            compute_type="auto",
            download_root="./models"
        )
    
    def test_language_detection(self):
        """Test simple language detection"""
        config = STTConfig(provider=STTProvider.WHISPER)
        stt = WhisperSTT(config)
        
        assert stt._detect_language("Hello world") == "en"
        assert stt._detect_language("Hola mundo") == "es"
        assert stt._detect_language("Bonjour") == "unknown"
```

## Integration Tests

```python
# tests/integration/test_pipeline.py
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock

from vangohear.pipeline import TranscriptionPipeline
from vangohear.session import SessionManager

class TestTranscriptionPipeline:
    """Test complete transcription pipeline"""
    
    @pytest.mark.asyncio
    async def test_pipeline_flow(self, temp_output_dir, mock_stt_provider):
        """Test pipeline data flow"""
        # Mock audio capture
        audio_capture = AsyncMock()
        audio_capture.start = AsyncMock()
        
        # Mock audio chunks
        async def audio_generator():
            for i in range(5):
                yield b'\x00' * 3200
        
        audio_capture.start.return_value = audio_generator()
        
        # Mock STT responses
        from vangohear.stt.base import TranscriptSegment
        
        async def stt_generator(chunk):
            yield TranscriptSegment(
                text=f"Segment {len(chunk)}",
                start_time=0.0,
                end_time=1.0,
                language="en",
                confidence=0.95
            )
        
        mock_stt_provider.process_audio = stt_generator
        
        # Create session manager
        session = SessionManager(
            session_title="Test Session",
            output_dir=temp_output_dir,
            save_mode="both"
        )
        
        # Run pipeline
        pipeline = TranscriptionPipeline(
            audio_capture=audio_capture,
            stt_provider=mock_stt_provider,
            session_manager=session
        )
        
        await pipeline.run()
        
        # Verify results
        assert len(session.segments) == 5
        assert session.session_dir.exists()
```

## End-to-End Tests

```python
# tests/e2e/test_full_workflow.py
import pytest
import subprocess
from pathlib import Path
from click.testing import CliRunner

from vangohear.cli.commands import cli

class TestFullWorkflow:
    """Test complete user workflows"""
    
    def test_cli_basic_workflow(self, temp_output_dir):
        """Test basic CLI workflow"""
        runner = CliRunner()
        
        # Test help command
        result = runner.invoke(cli, ['--help'])
        assert result.exit_code == 0
        assert "vangohear" in result.output
        
        # Test device listing
        result = runner.invoke(cli, ['devices'])
        assert result.exit_code == 0
        
        # Test doctor command
        result = runner.invoke(cli, ['doctor'])
        assert result.exit_code == 0
    
    @pytest.mark.skipif(not Path("/usr/local/bin/ffmpeg").exists(), 
                       reason="FFmpeg not installed")
    def test_audio_capture_real(self):
        """Test real audio capture (requires FFmpeg)"""
        # This would test actual audio capture
        # Skipped in CI, run locally
        pass
```

## Performance Tests

```python
# tests/performance/test_benchmarks.py
import pytest
import time
import asyncio
from memory_profiler import profile

from vangohear.serializers.ndjson import NDJSONWriter
from vangohear.models import Segment

class TestPerformance:
    """Performance and resource usage tests"""
    
    @pytest.mark.asyncio
    async def test_ndjson_write_speed(self, temp_output_dir):
        """Test NDJSON write performance"""
        output_file = temp_output_dir / "test.ndjson"
        
        async with NDJSONWriter(output_file) as writer:
            start = time.time()
            
            for i in range(1000):
                segment = Segment(
                    idx=i,
                    start=f"00:00:{i:02d}.000",
                    end=f"00:00:{i+1:02d}.000",
                    text=f"Segment {i}",
                    language="en"
                )
                await writer.write_segment(segment)
            
            elapsed = time.time() - start
            
        assert elapsed < 1.0  # Should write 1000 segments in < 1 second
        assert output_file.stat().st_size > 0
    
    @profile
    def test_memory_usage(self):
        """Test memory usage for large sessions"""
        segments = []
        
        for i in range(10000):
            segment = Segment(
                idx=i,
                start=f"00:{i//60:02d}:{i%60:02d}.000",
                end=f"00:{i//60:02d}:{(i%60)+1:02d}.000",
                text=f"This is segment number {i}",
                language="en"
            )
            segments.append(segment)
        
        # Memory usage should stay reasonable
        import psutil
        process = psutil.Process()
        memory_mb = process.memory_info().rss / 1024 / 1024
        
        assert memory_mb < 500  # Less than 500MB for 10k segments
```

## Test Coverage Configuration

```ini
# .coveragerc
[run]
source = src/vangohear
omit = 
    */tests/*
    */test_*.py
    */__pycache__/*

[report]
exclude_lines =
    pragma: no cover
    def __repr__
    raise AssertionError
    raise NotImplementedError
    if __name__ == .__main__.:
    if TYPE_CHECKING:

[html]
directory = htmlcov
```

## CI/CD Integration

```yaml
# .github/workflows/tests.yml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: macos-latest
    strategy:
      matrix:
        python-version: [3.11, 3.12]
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: ${{ matrix.python-version }}
    
    - name: Install dependencies
      run: |
        pip install uv
        uv pip install -e .[dev]
    
    - name: Run tests
      run: |
        pytest tests/ -v --cov=vangohear --cov-report=html
    
    - name: Upload coverage
      uses: codecov/codecov-action@v2
```

## Testing Commands

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=vangohear --cov-report=html

# Run specific test file
pytest tests/unit/test_audio_capture.py

# Run with verbose output
pytest -v

# Run only marked tests
pytest -m "not slow"

# Run with debugging
pytest --pdb

# Performance profiling
python -m cProfile -o profile.stats tests/performance/test_benchmarks.py
```

## Next Steps
1. Set up test infrastructure
2. Create test fixtures and sample data
3. Write comprehensive test suite
4. Set up CI/CD pipeline
5. Move to `08-deployment-guide.md`

---
**Status**: 🔵 Ready for Implementation
**Dependencies**: pytest, pytest-asyncio, pytest-cov
**Estimated Time**: 3 days