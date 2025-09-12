# vangohear

🎤 Bot-free desktop audio transcription for macOS - capture, transcribe, and integrate without meeting bots.

## Features

- **Bot-free**: No bots joining your meetings - captures directly from your desktop
- **Real-time STT**: Deepgram streaming (<1s) or local Whisper (2-5s)
- **Multi-format Output**: YAML, NDJSON streaming, SRT/VTT subtitles
- **Intervention System**: Add corrections, markers, and notes during recording
- **Webhook Integration**: Real-time segments to n8n, Make, or custom endpoints
- **Language Support**: Auto-detect Spanish/English (more coming)

## Quick Start

### Prerequisites

1. **macOS 11+** (Apple Silicon recommended)
2. **Python 3.11+**
3. **FFmpeg** with audio support
4. **BlackHole 2ch** virtual audio device

```bash
# Install system dependencies
brew install ffmpeg python@3.12 blackhole-2ch

# Install uv for package management
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Audio Setup

Create an Aggregate Device for system + mic capture:

```bash
./scripts/setup_aggregate_device.sh
```

Or manually:
1. Open Audio MIDI Setup
2. Click "+" → "Create Aggregate Device"
3. Name it "vangohear-aggregate"
4. Check both: ✓ BlackHole 2ch, ✓ Your microphone
5. Enable drift correction for BlackHole

### Installation

```bash
# Clone repository
git clone https://github.com/yourusername/vangohear.git
cd vangohear

# Install with uv
uv venv
source .venv/bin/activate
uv pip install -e ".[all]"

# Or with pip
pip install -e ".[all]"
```

### Basic Usage

```bash
# Check system setup
vangohear doctor

# List audio devices
vangohear devices

# Start transcription with Deepgram (real-time)
vangohear start --session "Team Meeting" --provider deepgram

# Use local Whisper (near-real-time)
vangohear start --session "Demo" --provider whisper --whisper-buffer 2.0

# With webhook integration
vangohear start --session "Live Event" --webhook-url "https://hooks.n8n.io/webhook/abc123"
```

### During Recording

Use intervention commands while recording:

```
/mark Important decision point
/correct -1 should be "technical term"
/clarify actually said "PostgreSQL"
/note Speaker changed to Sarah
```

Press `Ctrl+C` to stop recording.

## Output Structure

```
sessions/
└── 2025-09-09_15-32-10-team-meeting/
    ├── segments.ndjson     # Streaming output
    ├── transcript.yaml     # Final readable transcript
    ├── transcript.srt      # Subtitles
    └── transcript.vtt      # WebVTT subtitles
```

## Configuration

Create `~/.config/vangohear/config.yaml`:

```yaml
audio:
  sample_rate: 16000
  use_vad: true
  vad_aggressiveness: 2

stt:
  provider: deepgram
  language: auto
  whisper_buffer: 2.0  # Seconds for local Whisper

webhook:
  enabled: true
  url: "https://your-webhook.com"
  headers:
    Authorization: "Bearer token"

output:
  directory: ~/Documents/vangohear
  save_mode: both  # stream, final, or both
```

## STT Providers

### Deepgram (Cloud)
- **Latency**: <1 second
- **Quality**: 95%+ accuracy
- **Cost**: $0.0125/minute
- **Setup**: Set `DEEPGRAM_API_KEY` environment variable

### Whisper (Local)
- **Latency**: 2-5 seconds (buffered)
- **Quality**: 85-95% depending on model
- **Cost**: Free
- **Models**: tiny (fast) → base → small → medium → large (accurate)

## Performance

| Metric | Target | Actual |
|--------|--------|--------|
| Deepgram Latency | <1s | ~500ms |
| Whisper Latency | <5s | 2-3s (base model) |
| Memory Usage | <500MB/hour | ~200MB/hour |
| CPU Usage | <40% active | 15-30% |
| Transcription Accuracy | >85% | 90-95% |

## Troubleshooting

### No Audio Captured
- Verify aggregate device exists: `vangohear doctor --test-aggregate`
- Check BlackHole is set as output in System Preferences
- Try dual-input mode as fallback

### High Latency
- For Whisper: Reduce buffer with `--whisper-buffer 1.0`
- Ensure VAD is enabled: `--vad`
- Check CPU usage and close other apps

### Webhook Failures
- Check webhook URL is accessible
- Verify authentication headers
- Check logs for retry attempts

## Development

```bash
# Run tests
pytest tests/ -v

# Type checking
mypy src/vangohear

# Linting
ruff check src/
black src/

# Build package
python -m build
```

## Roadmap

- [x] MVP: macOS audio capture + STT
- [x] Intervention system
- [x] Webhook integration
- [ ] Speaker diarization
- [ ] Word-level timestamps
- [ ] Linux/Windows support
- [ ] More languages (FR, DE, PT, ZH)
- [ ] Live web dashboard

## Contributing

Contributions welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## License

MIT - See [LICENSE](LICENSE) for details.

## Acknowledgments

- [BlackHole](https://existential.audio/blackhole/) for virtual audio
- [Deepgram](https://deepgram.com) for streaming STT
- [faster-whisper](https://github.com/guillaumekln/faster-whisper) for local transcription