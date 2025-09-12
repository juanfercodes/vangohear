# 01 - Project Overview: vangohear-desktop

## Executive Summary
vangohear-desktop is a "bot-free" CLI tool for real-time audio capture and speech-to-text transcription on macOS. It captures system audio + microphone, performs real-time STT (Spanish/English), and exports transcripts in multiple formats with webhook integration capabilities.

## Core Value Proposition
- **Bot-free**: No need for bots joining meetings
- **Real-time**: Live transcription with low latency
- **Flexible Output**: NDJSON streaming, YAML, SRT/VTT formats
- **Integration Ready**: Webhook support for n8n/Make automation

## Project Structure
```
vangohear/
├── src/
│   └── vangohear/
│       ├── __init__.py
│       ├── __main__.py           # CLI entry point
│       ├── audio/
│       │   ├── __init__.py
│       │   ├── capture.py        # FFmpeg audio capture
│       │   └── devices.py        # Audio device management
│       ├── stt/
│       │   ├── __init__.py
│       │   ├── base.py           # Abstract STT provider
│       │   ├── deepgram.py       # Deepgram streaming
│       │   └── whisper.py        # faster-whisper local
│       ├── serializers/
│       │   ├── __init__.py
│       │   ├── ndjson.py         # NDJSON streaming
│       │   ├── yaml.py           # YAML output
│       │   └── subtitles.py      # SRT/VTT generation
│       ├── webhooks/
│       │   ├── __init__.py
│       │   └── client.py         # Webhook dispatcher
│       ├── cli/
│       │   ├── __init__.py
│       │   └── commands.py       # Click CLI commands
│       └── config.py              # Configuration management
├── tests/
├── sessions/                     # Output directory
├── config.example.yaml
├── pyproject.toml
├── README.md
└── CLAUDE.md

```

## Technology Stack

### Core Dependencies
- **Python 3.12+**: Modern async support
- **FFmpeg**: Audio capture via avfoundation
- **BlackHole 2ch**: Virtual audio device for system audio capture

### Python Libraries
```toml
# pyproject.toml dependencies
[project]
dependencies = [
    "click>=8.1.0",           # CLI framework
    "pyyaml>=6.0",            # YAML serialization
    "python-dotenv>=1.0",     # Environment management
    "httpx>=0.25.0",          # Async HTTP for webhooks
    "pydantic>=2.0",          # Data validation
    "rich>=13.0",             # Terminal UI
    "deepgram-sdk>=3.0",      # Deepgram API (optional)
    "faster-whisper>=1.0",    # Local whisper (optional)
    "numpy",                  # Audio processing
    "sounddevice",            # Audio device listing
]
```

## Key Design Decisions

### 1. Audio Pipeline
- **Capture**: FFmpeg with avfoundation (macOS native)
- **Routing**: BlackHole for system audio + physical mic
- **Format**: PCM 16-bit, 16kHz mono for STT compatibility

### 2. STT Architecture
- **Provider Pattern**: Abstract base class for STT providers
- **Streaming First**: Prioritize real-time over batch processing
- **Language Detection**: Auto-detect ES/EN when possible

### 3. Data Serialization
- **Dual Output**: Stream (NDJSON) + Final (YAML)
- **Incremental Writes**: Append-only for reliability
- **Human Readable**: YAML with clean formatting

### 4. Session Management
```yaml
# Session structure
session:
  id: "2025-09-09_15-32-10-acme-sync"
  title: "Acme Sync Meeting"
  started_at: "2025-09-09T15:32:10Z"
  provider: "deepgram"
  language_mode: "auto"
  
segments:
  - idx: 1
    start: "00:00:01.234"
    end: "00:00:05.678"
    text: "Hello everyone, let's begin"
    language: "en"
    confidence: 0.95
```

## Development Workflow

### Phase 1: Foundation (Week 1)
- [ ] Project setup with uv/poetry
- [ ] Basic CLI structure with Click
- [ ] Configuration management
- [ ] Logging infrastructure

### Phase 2: Audio Capture (Week 1-2)
- [ ] FFmpeg integration
- [ ] BlackHole setup documentation
- [ ] Audio device detection
- [ ] Test audio pipeline

### Phase 3: STT Integration (Week 2-3)
- [ ] Abstract STT provider interface
- [ ] Deepgram streaming implementation
- [ ] Faster-whisper local option
- [ ] Language detection logic

### Phase 4: Serialization (Week 3)
- [ ] NDJSON streaming writer
- [ ] YAML formatter
- [ ] SRT/VTT generators
- [ ] Session file management

### Phase 5: Integration (Week 4)
- [ ] Webhook dispatcher
- [ ] CLI commands
- [ ] End-to-end testing
- [ ] Documentation

## Success Criteria

### MVP Requirements
✅ Capture system + mic audio on macOS
✅ Real-time STT with < 2s latency
✅ YAML output with readable format
✅ Session-based file organization
✅ Basic webhook support

### Quality Metrics
- Transcription accuracy > 85% (good audio)
- Memory usage < 500MB for 1-hour session
- CPU usage < 30% on M1 Mac
- Zero data loss on interruption

## Risk Mitigation

### Technical Risks
1. **Audio sync issues**: Buffer management, timestamp alignment
2. **STT latency**: Streaming optimization, chunk sizing
3. **Memory leaks**: Proper cleanup, bounded buffers

### Mitigation Strategies
- Incremental development with testing at each phase
- Fallback options (local vs cloud STT)
- Graceful degradation on errors
- Session recovery from partial data

## Next Steps
1. Review and approve project structure
2. Set up development environment
3. Begin with `02-audio-infrastructure.md`
4. Create initial test harness

---
**Status**: 🔵 Planning
**Last Updated**: 2025-09-09
**Owner**: vangohear team