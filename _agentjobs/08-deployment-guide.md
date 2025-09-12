# 08 - Deployment Guide

## Overview
Complete deployment guide for local installation, packaging, and distribution of vangohear.

## Development Setup

### Prerequisites
```bash
# macOS requirements
- macOS 11+ (M1/M2 recommended)
- Python 3.11 or 3.12
- FFmpeg with audio support
- BlackHole 2ch audio driver

# Install system dependencies
brew install ffmpeg python@3.12
brew install blackhole-2ch

# Install uv for Python package management
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Project Setup
```bash
# Clone repository
git clone https://github.com/yourusername/vangohear.git
cd vangohear

# Create virtual environment with uv
uv venv
source .venv/bin/activate

# Install dependencies
uv pip install -e ".[dev]"

# Or with poetry
poetry install --with dev
```

## Package Configuration

### pyproject.toml
```toml
[project]
name = "vangohear"
version = "0.1.0"
description = "Bot-free audio transcription CLI for macOS"
readme = "README.md"
requires-python = ">=3.11"
license = {text = "MIT"}
authors = [
    {name = "Your Name", email = "your.email@example.com"}
]
keywords = ["transcription", "speech-to-text", "audio", "cli"]
classifiers = [
    "Development Status :: 4 - Beta",
    "Environment :: Console",
    "Intended Audience :: Developers",
    "License :: OSI Approved :: MIT License",
    "Operating System :: MacOS",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "Topic :: Multimedia :: Sound/Audio :: Speech",
]

dependencies = [
    "click>=8.1.0",
    "pyyaml>=6.0",
    "python-dotenv>=1.0",
    "httpx>=0.25.0",
    "pydantic>=2.0",
    "rich>=13.0",
    "aiofiles>=23.0",
    "numpy>=1.24",
    "sounddevice>=0.4",
]

[project.optional-dependencies]
deepgram = [
    "deepgram-sdk>=3.0",
]
whisper = [
    "faster-whisper>=1.0",
]
dev = [
    "pytest>=7.0",
    "pytest-asyncio>=0.21",
    "pytest-cov>=4.0",
    "black>=23.0",
    "ruff>=0.1",
    "mypy>=1.0",
    "pre-commit>=3.0",
]
all = [
    "vangohear[deepgram,whisper]",
]

[project.scripts]
vangohear = "vangohear.cli.commands:main"

[project.urls]
Homepage = "https://github.com/yourusername/vangohear"
Documentation = "https://vangohear.readthedocs.io"
Repository = "https://github.com/yourusername/vangohear"
Issues = "https://github.com/yourusername/vangohear/issues"

[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]

[tool.ruff]
line-length = 88
target-version = "py311"
select = ["E", "F", "W", "C90", "I", "N", "UP", "B", "A", "C4", "PT", "SIM"]
ignore = ["E501"]

[tool.black]
line-length = 88
target-version = ['py311']

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"

[tool.coverage.run]
source = ["src/vangohear"]
```

## Installation Methods

### 1. User Installation (pip)
```bash
# Install from PyPI (when published)
pip install vangohear

# Install with all STT providers
pip install vangohear[all]

# Install with specific provider
pip install vangohear[deepgram]
pip install vangohear[whisper]
```

### 2. Development Installation
```bash
# Clone and install in editable mode
git clone https://github.com/yourusername/vangohear.git
cd vangohear
pip install -e ".[dev]"
```

### 3. Homebrew Formula (Future)
```ruby
# homebrew-vangohear/Formula/vangohear.rb
class Vangohear < Formula
  desc "Bot-free audio transcription CLI for macOS"
  homepage "https://github.com/yourusername/vangohear"
  url "https://github.com/yourusername/vangohear/archive/v0.1.0.tar.gz"
  sha256 "..."
  license "MIT"
  
  depends_on "python@3.12"
  depends_on "ffmpeg"
  
  def install
    virtualenv_install_with_resources
  end
  
  test do
    system "#{bin}/vangohear", "--version"
  end
end
```

## Configuration Files

### System Configuration
```bash
# Create config directory
mkdir -p ~/.config/vangohear

# Copy example configuration
cp config.example.yaml ~/.config/vangohear/config.yaml

# Edit configuration
nano ~/.config/vangohear/config.yaml
```

### Environment Variables
```bash
# ~/.zshrc or ~/.bashrc
export DEEPGRAM_API_KEY="your-api-key"
export VANGOHEAR_CONFIG="$HOME/.config/vangohear/config.yaml"
export VANGOHEAR_OUTPUT_DIR="$HOME/Documents/Transcripts"
```

## System Setup

### Audio Configuration
```bash
#!/bin/bash
# scripts/setup_audio.sh

echo "🎤 Setting up audio configuration for vangohear..."

# Check BlackHole installation
if system_profiler SPAudioDataType | grep -q "BlackHole"; then
    echo "✅ BlackHole detected"
else
    echo "❌ BlackHole not found. Installing..."
    brew install blackhole-2ch
fi

# Create multi-output device
osascript <<EOF
tell application "Audio MIDI Setup"
    activate
end tell
EOF

echo "📝 Instructions:"
echo "1. In Audio MIDI Setup, click '+' → 'Create Multi-Output Device'"
echo "2. Check both 'BlackHole 2ch' and 'Built-in Output'"
echo "3. Name it 'vangohear-output'"
echo "4. Set as system output when transcribing"
```

### First Run Setup
```python
#!/usr/bin/env python3
# scripts/first_run.py

import os
import sys
from pathlib import Path
import click

@click.command()
def setup():
    """First-run setup wizard"""
    click.echo("🚀 Welcome to vangohear setup!")
    
    # Check Python version
    if sys.version_info < (3, 11):
        click.echo("❌ Python 3.11+ required")
        sys.exit(1)
    
    # Check FFmpeg
    if os.system("which ffmpeg > /dev/null 2>&1") != 0:
        click.echo("❌ FFmpeg not found. Install with: brew install ffmpeg")
        sys.exit(1)
    
    # Create directories
    dirs = [
        Path.home() / ".config" / "vangohear",
        Path.home() / "Documents" / "vangohear" / "sessions"
    ]
    
    for dir_path in dirs:
        dir_path.mkdir(parents=True, exist_ok=True)
        click.echo(f"✅ Created {dir_path}")
    
    # API key setup
    if click.confirm("Do you have a Deepgram API key?"):
        api_key = click.prompt("Enter your API key", hide_input=True)
        
        env_file = Path.home() / ".config" / "vangohear" / ".env"
        with open(env_file, 'w') as f:
            f.write(f"DEEPGRAM_API_KEY={api_key}\n")
        
        click.echo("✅ API key saved")
    
    # Test audio
    if click.confirm("Test audio capture?"):
        os.system("vangohear doctor --test-audio")
    
    click.echo("\n✨ Setup complete! Run 'vangohear --help' to get started")

if __name__ == "__main__":
    setup()
```

## Distribution

### Building Package
```bash
# Build distribution packages
python -m build

# This creates:
# dist/vangohear-0.1.0.tar.gz (source distribution)
# dist/vangohear-0.1.0-py3-none-any.whl (wheel)
```

### Publishing to PyPI
```bash
# Test PyPI first
python -m twine upload --repository testpypi dist/*

# Install from Test PyPI
pip install --index-url https://test.pypi.org/simple/ vangohear

# Production PyPI
python -m twine upload dist/*
```

### GitHub Release
```yaml
# .github/workflows/release.yml
name: Release

on:
  push:
    tags:
      - 'v*'

jobs:
  release:
    runs-on: macos-latest
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.12'
    
    - name: Install dependencies
      run: |
        pip install build twine
    
    - name: Build package
      run: python -m build
    
    - name: Create Release
      uses: softprops/action-gh-release@v1
      with:
        files: dist/*
        generate_release_notes: true
    
    - name: Publish to PyPI
      env:
        TWINE_USERNAME: __token__
        TWINE_PASSWORD: ${{ secrets.PYPI_TOKEN }}
      run: python -m twine upload dist/*
```

## Docker Support (Optional)

```dockerfile
# Dockerfile
FROM python:3.12-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Install vangohear
RUN pip install vangohear[all]

# Create user
RUN useradd -m -s /bin/bash vangohear
USER vangohear
WORKDIR /home/vangohear

# Entry point
ENTRYPOINT ["vangohear"]
CMD ["--help"]
```

## Troubleshooting

### Common Issues

#### 1. Permission Denied for Microphone
```bash
# macOS: Grant Terminal microphone access
# System Preferences → Security & Privacy → Microphone → Terminal
```

#### 2. BlackHole Not Working
```bash
# Restart CoreAudio
sudo killall coreaudiod

# Reset audio permissions
tccutil reset Microphone
```

#### 3. Import Errors
```bash
# Ensure correct Python version
python --version  # Should be 3.11+

# Reinstall with all dependencies
pip install -e ".[all]" --force-reinstall
```

#### 4. Slow Whisper Performance
```python
# Use smaller model for real-time
vangohear start --provider whisper --config whisper_tiny.yaml

# whisper_tiny.yaml
stt:
  model: tiny  # Instead of base/small/medium
```

## Performance Tuning

### System Optimization
```bash
# Increase file descriptor limit
ulimit -n 4096

# Nice priority for real-time processing
nice -n -10 vangohear start --session "Important"
```

### Configuration Optimization
```yaml
# config_optimized.yaml
audio:
  chunk_duration: 0.05  # Smaller chunks for lower latency
  
stt:
  provider: deepgram  # Lower latency than whisper
  
output:
  save_mode: stream  # Don't wait for final processing
```

## Monitoring

```bash
# Monitor resource usage
vangohear start --session "Test" &
PID=$!

# Watch CPU/Memory
while kill -0 $PID 2>/dev/null; do
    ps aux | grep $PID | grep -v grep
    sleep 5
done
```

## Next Steps
1. Package and test installation
2. Set up CI/CD pipeline
3. Create installation scripts
4. Write user documentation
5. Move to `09-roadmap-future.md`

---
**Status**: 🔵 Ready for Implementation
**Dependencies**: setuptools, build, twine
**Estimated Time**: 1-2 days