# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview
vangohear is a "bot-free" CLI tool for real-time audio transcription on macOS. It captures system audio + microphone, performs speech-to-text (Spanish/English), and outputs in multiple formats with webhook integration.

## Critical Audio Architecture Notes

### ⚠️ IMPORTANT: Audio Mixing Approach
The audio capture MUST use one of these approaches:
1. **Aggregate Device (Recommended)**: Create "vangohear-aggregate" in Audio MIDI Setup combining BlackHole + Mic
2. **Dual FFmpeg Inputs**: Use `-filter_complex amix=inputs=2` to mix separate inputs

**NEVER** use `"mic_idx:system_idx"` format - this is for video:audio, not audio mixing!

### Intervention System
User interventions are separate from audio stream:
- `/mark` - Add marker
- `/correct` - Correct last segment  
- `/clarify` - Add clarification
- `/note` - Add contextual note

## Development Commands

```bash
# Setup environment
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"

# Run tests
pytest tests/ -v --cov=vangohear

# Type checking
mypy src/vangohear

# Linting
ruff check src/
black src/ --check

# Audio setup
./scripts/setup_aggregate_device.sh

# Test audio capture
vangohear doctor --test-aggregate
vangohear doctor --test-mixing

# Start transcription
vangohear start --session "Meeting" --provider deepgram
vangohear start --session "Test" --provider whisper --whisper-buffer 1.5
```

## Code Architecture

```
src/vangohear/
├── audio/
│   ├── capture.py      # FFmpeg/sounddevice capture with aggregate/dual-input
│   ├── devices.py      # Device discovery using sounddevice (NOT FFmpeg stderr)
│   └── vad.py          # WebRTC VAD (NOT amplitude threshold)
├── stt/
│   ├── base.py         # Abstract provider with Pydantic v2 configs
│   ├── deepgram.py     # Real-time streaming (<1s latency)
│   └── whisper.py      # Near-real-time (2-5s latency, buffered)
├── interventions.py    # User intervention handling
├── pipeline.py         # AsyncIO TaskGroup with backpressure
└── webhooks/
    └── client.py       # Idempotent delivery with jittered backoff
```

## Key Implementation Details

### Audio Capture
- Use `sounddevice.query_devices()` for device listing
- Add FFmpeg low-latency flags: `-fflags nobuffer -flags low_delay`
- Implement watchdog for FFmpeg process restart
- VAD with webrtcvad (aggressiveness 2 default)

### STT Providers
- **Deepgram**: True streaming, <1s latency
- **Whisper**: Buffered processing, 2-5s latency (be clear about this!)
- Configurable buffer size with `--whisper-buffer`

### Data Pipeline
- Bounded asyncio.Queue (maxsize=50-100) for backpressure
- Track dropped frames in metrics
- Graceful shutdown with signal handlers
- Idempotent finalization

### Webhooks
- Idempotency keys: `f"{session_id}:{segment_idx}"`
- Jittered exponential backoff
- Max concurrent requests: 5
- Optional SQLite queue for offline

### Configuration
- Use Pydantic v2 with validation
- Support .env files via pydantic-settings
- Validate all configs at startup

## Testing Requirements

- Mark macOS-only tests with `@pytest.mark.macos_only`
- Mock subprocess and network calls thoroughly
- Use property-based testing for serializers
- Test both aggregate and dual-input audio paths

## Performance Targets

- Deepgram latency: <1s
- Whisper latency: <5s (with appropriate buffer)
- Memory: <200MB baseline, <500MB/hour
- CPU: <15% idle, <40% active
- No data loss on SIGINT/SIGTERM

## Common Issues & Solutions

1. **Audio not capturing**: Check aggregate device exists or use dual-input fallback
2. **High latency**: Reduce whisper buffer, ensure VAD enabled
3. **Dropped frames**: Check queue depth metrics, adjust maxsize
4. **Webhook failures**: Verify idempotency keys, check retry logs

## Dependencies to Install

```bash
pip install sounddevice webrtcvad pydantic>=2.5 pydantic-settings
```

## DO NOT

- Parse FFmpeg stderr for device discovery
- Use simple amplitude threshold for VAD
- Assume Whisper is real-time streaming
- Skip validation on user inputs
- Ignore backpressure in audio pipeline
- Send webhooks without idempotency keys