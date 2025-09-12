# 05 - CLI Interface

## Overview
Command-line interface using Click framework for intuitive user interaction and configuration management.

## CLI Structure

### Main Entry Point
```python
# src/vangohear/cli/commands.py
import click
import asyncio
import logging
from pathlib import Path
from typing import Optional
import sys

from ..config import load_config, ConfigSchema
from ..audio.devices import DeviceManager
from ..audio.capture import AudioCapture, AudioConfig
from ..stt.factory import STTFactory
from ..stt.base import STTConfig, STTProvider, Language
from ..session import SessionManager
from ..pipeline import TranscriptionPipeline

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@click.group()
@click.version_option(version="0.1.0")
@click.option('--debug/--no-debug', default=False, help='Enable debug logging')
@click.pass_context
def cli(ctx, debug):
    """vangohear - Bot-free audio transcription CLI"""
    if debug:
        logging.getLogger().setLevel(logging.DEBUG)
    ctx.ensure_object(dict)

@cli.command()
@click.option('--provider', 
              type=click.Choice(['deepgram', 'whisper']), 
              default='deepgram',
              help='STT provider to use')
@click.option('--lang', 
              type=click.Choice(['auto', 'es', 'en']), 
              default='auto',
              help='Language for transcription')
@click.option('--input', 
              type=click.Choice(['system', 'mic', 'system+mic']), 
              default='system+mic',
              help='Audio input source')
@click.option('--save', 
              type=click.Choice(['stream', 'final', 'both']), 
              default='both',
              help='Save mode for transcripts')
@click.option('--session', 
              required=True,
              help='Session name/title')
@click.option('--outdir', 
              type=click.Path(path_type=Path),
              default=Path('sessions'),
              help='Output directory')
@click.option('--config', 
              type=click.Path(exists=True, path_type=Path),
              help='Configuration file')
@click.option('--webhook-url',
              help='Webhook URL for real-time segments')
@click.option('--api-key',
              envvar='DEEPGRAM_API_KEY',
              help='API key for STT provider')
@click.pass_context
def start(ctx, provider, lang, input, save, session, outdir, config, webhook_url, api_key):
    """Start audio capture and transcription"""
    
    # Load configuration
    if config:
        cfg = load_config(config)
    else:
        cfg = ConfigSchema()
    
    # Override with CLI arguments
    if provider:
        cfg.stt.provider = provider
    if lang:
        cfg.stt.language = lang
    if api_key:
        cfg.stt.api_key = api_key
    
    # Setup audio input
    audio_device = _get_audio_device(input)
    
    # Log configuration
    click.echo(f"🎤 Starting transcription session: {session}")
    click.echo(f"   Provider: {provider}")
    click.echo(f"   Language: {lang}")
    click.echo(f"   Input: {input} → {audio_device}")
    click.echo(f"   Save mode: {save}")
    click.echo(f"   Output: {outdir / session}")
    
    if webhook_url:
        click.echo(f"   Webhook: {webhook_url}")
    
    click.echo("\n📝 Transcription starting... Press Ctrl+C to stop\n")
    
    # Run async pipeline
    try:
        asyncio.run(_run_pipeline(
            session_title=session,
            audio_device=audio_device,
            stt_config=cfg.stt,
            save_mode=save,
            output_dir=outdir,
            webhook_url=webhook_url
        ))
    except KeyboardInterrupt:
        click.echo("\n\n✅ Transcription stopped by user")
    except Exception as e:
        click.echo(f"\n❌ Error: {e}", err=True)
        sys.exit(1)

@cli.command()
def devices():
    """List available audio devices"""
    click.echo("🔍 Detecting audio devices...\n")
    
    audio_devices, _ = DeviceManager.list_devices()
    
    if not audio_devices:
        click.echo("❌ No audio devices found")
        return
    
    click.echo("Available Audio Devices:")
    click.echo("=" * 50)
    
    for device in audio_devices:
        marker = "🎤" if "microphone" in device.name.lower() else "🔊"
        click.echo(f"{marker} [{device.index}] {device.name}")
    
    click.echo("\n💡 Tip: Use device index or name with --input option")
    click.echo("   Example: vangohear start --input ':1' --session 'Meeting'")

@cli.command()
@click.option('--check-ffmpeg', is_flag=True, help='Check FFmpeg installation')
@click.option('--check-blackhole', is_flag=True, help='Check BlackHole installation')
@click.option('--test-audio', is_flag=True, help='Test audio capture')
@click.option('--test-stt', is_flag=True, help='Test STT connection')
def doctor(check_ffmpeg, check_blackhole, test_audio, test_stt):
    """System diagnostics and health check"""
    import subprocess
    import shutil
    
    all_checks = not any([check_ffmpeg, check_blackhole, test_audio, test_stt])
    
    click.echo("🏥 Running system diagnostics...\n")
    
    # Check FFmpeg
    if all_checks or check_ffmpeg:
        if shutil.which("ffmpeg"):
            result = subprocess.run(["ffmpeg", "-version"], 
                                  capture_output=True, text=True)
            version = result.stdout.split('\n')[0]
            click.echo(f"✅ FFmpeg: {version}")
        else:
            click.echo("❌ FFmpeg: Not installed")
            click.echo("   Install with: brew install ffmpeg")
    
    # Check BlackHole
    if all_checks or check_blackhole:
        result = subprocess.run(["system_profiler", "SPAudioDataType"], 
                              capture_output=True, text=True)
        if "BlackHole" in result.stdout:
            click.echo("✅ BlackHole: Installed")
        else:
            click.echo("❌ BlackHole: Not installed")
            click.echo("   Download from: https://existential.audio/blackhole/")
    
    # Test audio capture
    if all_checks or test_audio:
        click.echo("\n🎤 Testing audio capture...")
        try:
            asyncio.run(_test_audio_capture())
            click.echo("✅ Audio capture: Working")
        except Exception as e:
            click.echo(f"❌ Audio capture: {e}")
    
    # Test STT connection
    if all_checks or test_stt:
        click.echo("\n🗣️ Testing STT providers...")
        
        # Test Deepgram
        if os.getenv("DEEPGRAM_API_KEY"):
            try:
                asyncio.run(_test_stt_provider("deepgram"))
                click.echo("✅ Deepgram: Connected")
            except Exception as e:
                click.echo(f"❌ Deepgram: {e}")
        else:
            click.echo("⚠️  Deepgram: No API key set")
        
        # Test Whisper
        try:
            asyncio.run(_test_stt_provider("whisper"))
            click.echo("✅ Whisper: Available")
        except Exception as e:
            click.echo(f"❌ Whisper: {e}")

async def _run_pipeline(session_title: str,
                       audio_device: str,
                       stt_config: STTConfig,
                       save_mode: str,
                       output_dir: Path,
                       webhook_url: Optional[str]) -> None:
    """Run the transcription pipeline"""
    
    # Setup components
    audio_capture = AudioCapture(AudioConfig())
    stt_provider = STTFactory.create(stt_config)
    session_manager = SessionManager(
        session_title=session_title,
        output_dir=output_dir,
        save_mode=save_mode
    )
    
    # Configure webhook if provided
    if webhook_url:
        from ..webhooks.client import WebhookClient
        webhook_client = WebhookClient(webhook_url)
        session_manager.add_listener(webhook_client.send_segment)
    
    # Create and run pipeline
    pipeline = TranscriptionPipeline(
        audio_capture=audio_capture,
        stt_provider=stt_provider,
        session_manager=session_manager
    )
    
    await pipeline.run()

def _get_audio_device(input_type: str) -> str:
    """Get audio device string based on input type"""
    if input_type == "system":
        return ":BlackHole 2ch"
    elif input_type == "mic":
        return "MacBook Pro Microphone:"
    else:  # system+mic
        return DeviceManager.get_composite_device()

async def _test_audio_capture():
    """Test audio capture functionality"""
    config = AudioConfig(chunk_duration=0.1)
    capture = AudioCapture(config)
    
    chunks = 0
    async for chunk in capture.start(":0"):
        chunks += 1
        if chunks >= 10:
            break
    
    if chunks < 10:
        raise Exception("Could not capture enough audio data")

async def _test_stt_provider(provider: str):
    """Test STT provider connection"""
    config = STTConfig(
        provider=STTProvider[provider.upper()],
        language=Language.AUTO
    )
    
    stt = STTFactory.create(config)
    await stt.connect()
    await stt.disconnect()

# Main entry point
@click.command()
@click.argument('args', nargs=-1)
def main(args):
    """Main entry point wrapper"""
    cli(args or ['--help'])
```

### Configuration Management
```python
# src/vangohear/config.py
import os
from pathlib import Path
from typing import Optional, Dict, Any
import yaml
from dataclasses import dataclass, field
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

@dataclass
class AudioConfigSchema:
    """Audio configuration schema"""
    sample_rate: int = 16000
    channels: int = 1
    chunk_duration: float = 0.1
    device_preferences: Dict[str, str] = field(default_factory=lambda: {
        "system": "BlackHole 2ch",
        "mic": "MacBook Pro Microphone"
    })

@dataclass
class STTConfigSchema:
    """STT configuration schema"""
    provider: str = "deepgram"
    language: str = "auto"
    api_key: Optional[str] = None
    model: str = "base"
    enable_punctuation: bool = True
    enable_diarization: bool = False
    
    def __post_init__(self):
        # Load API key from environment if not set
        if not self.api_key:
            if self.provider == "deepgram":
                self.api_key = os.getenv("DEEPGRAM_API_KEY")

@dataclass
class WebhookConfigSchema:
    """Webhook configuration schema"""
    enabled: bool = False
    url: Optional[str] = None
    headers: Dict[str, str] = field(default_factory=dict)
    retry_count: int = 3
    timeout: float = 5.0

@dataclass
class ConfigSchema:
    """Main configuration schema"""
    audio: AudioConfigSchema = field(default_factory=AudioConfigSchema)
    stt: STTConfigSchema = field(default_factory=STTConfigSchema)
    webhook: WebhookConfigSchema = field(default_factory=WebhookConfigSchema)
    output: Dict[str, Any] = field(default_factory=lambda: {
        "directory": "sessions",
        "save_mode": "both",
        "formats": ["yaml", "srt", "vtt"]
    })

def load_config(config_path: Optional[Path] = None) -> ConfigSchema:
    """Load configuration from file or defaults"""
    if not config_path:
        config_path = Path("config.yaml")
    
    if config_path.exists():
        with open(config_path) as f:
            data = yaml.safe_load(f)
            
        # Parse nested configs
        config = ConfigSchema()
        
        if "audio" in data:
            config.audio = AudioConfigSchema(**data["audio"])
        if "stt" in data:
            config.stt = STTConfigSchema(**data["stt"])
        if "webhook" in data:
            config.webhook = WebhookConfigSchema(**data["webhook"])
        if "output" in data:
            config.output = data["output"]
        
        return config
    
    return ConfigSchema()

def save_config(config: ConfigSchema, config_path: Path) -> None:
    """Save configuration to file"""
    data = {
        "audio": {
            "sample_rate": config.audio.sample_rate,
            "channels": config.audio.channels,
            "chunk_duration": config.audio.chunk_duration,
            "device_preferences": config.audio.device_preferences
        },
        "stt": {
            "provider": config.stt.provider,
            "language": config.stt.language,
            "model": config.stt.model,
            "enable_punctuation": config.stt.enable_punctuation,
            "enable_diarization": config.stt.enable_diarization
        },
        "webhook": {
            "enabled": config.webhook.enabled,
            "url": config.webhook.url,
            "headers": config.webhook.headers,
            "retry_count": config.webhook.retry_count,
            "timeout": config.webhook.timeout
        },
        "output": config.output
    }
    
    with open(config_path, 'w') as f:
        yaml.dump(data, f, default_flow_style=False)
```

## Usage Examples

### Basic Usage
```bash
# Start with Deepgram
vangohear start --provider deepgram --session "Team Meeting"

# Use local Whisper
vangohear start --provider whisper --lang es --session "Spanish Demo"

# System audio only
vangohear start --input system --session "Webinar Recording"

# With webhook integration
vangohear start --session "Live Event" --webhook-url "https://hooks.n8n.io/webhook/123"
```

### Advanced Usage
```bash
# Custom configuration file
vangohear start --config custom.yaml --session "Project Review"

# Streaming only (no final output)
vangohear start --save stream --session "Real-time Monitor"

# Custom output directory
vangohear start --outdir /Users/me/transcripts --session "Important Call"
```

### Configuration File Example
```yaml
# config.example.yaml
audio:
  sample_rate: 16000
  channels: 1
  chunk_duration: 0.1
  device_preferences:
    system: "BlackHole 2ch"
    mic: "MacBook Pro Microphone"

stt:
  provider: deepgram
  language: auto
  model: nova-2
  enable_punctuation: true
  enable_diarization: false

webhook:
  enabled: false
  url: null
  headers:
    Authorization: "Bearer token"
  retry_count: 3
  timeout: 5.0

output:
  directory: sessions
  save_mode: both
  formats:
    - yaml
    - srt
    - vtt
```

## Shell Completion

```bash
# Enable shell completion for bash
_VANGOHEAR_COMPLETE=bash_source vangohear > ~/.vangohear-complete.bash
echo '. ~/.vangohear-complete.bash' >> ~/.bashrc

# Enable for zsh
_VANGOHEAR_COMPLETE=zsh_source vangohear > ~/.vangohear-complete.zsh
echo '. ~/.vangohear-complete.zsh' >> ~/.zshrc

# Enable for fish
_VANGOHEAR_COMPLETE=fish_source vangohear > ~/.config/fish/completions/vangohear.fish
```

## Error Handling

```python
# src/vangohear/cli/errors.py
import click
import sys

class VangoHearError(click.ClickException):
    """Base exception for vangohear CLI"""
    pass

class AudioDeviceError(VangoHearError):
    """Audio device not found or not accessible"""
    def __init__(self, device: str):
        super().__init__(f"Audio device not found: {device}")

class STTProviderError(VangoHearError):
    """STT provider connection or configuration error"""
    def __init__(self, provider: str, message: str):
        super().__init__(f"STT provider '{provider}' error: {message}")

class ConfigurationError(VangoHearError):
    """Configuration file or parameter error"""
    def __init__(self, message: str):
        super().__init__(f"Configuration error: {message}")

def handle_errors(func):
    """Decorator for error handling in CLI commands"""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except VangoHearError as e:
            click.echo(f"❌ {e}", err=True)
            sys.exit(1)
        except KeyboardInterrupt:
            click.echo("\n\n⚠️  Interrupted by user", err=True)
            sys.exit(130)
        except Exception as e:
            click.echo(f"💥 Unexpected error: {e}", err=True)
            if click.get_current_context().obj.get('debug'):
                import traceback
                traceback.print_exc()
            sys.exit(1)
    return wrapper
```

## Next Steps
1. Implement CLI commands
2. Add configuration validation
3. Create shell completion scripts
4. Test user workflows
5. Move to `06-webhook-integration.md`

---
**Status**: 🔵 Ready for Implementation
**Dependencies**: click, pyyaml, python-dotenv
**Estimated Time**: 2 days