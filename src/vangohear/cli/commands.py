"""CLI commands for vangohear."""

import click
import asyncio
import logging
import sys
from pathlib import Path
from typing import Optional
import sounddevice as sd
from rich.console import Console
from rich.table import Table
from rich.logging import RichHandler

from vangohear.config import Settings
from vangohear.models import Language, STTProvider
from vangohear.logging_config import setup_logging
from vangohear import __version__

console = Console()

@click.group()
@click.version_option(version=__version__)
@click.option('--debug/--no-debug', default=False, help='Enable debug logging')
@click.option('--config', type=click.Path(exists=True, path_type=Path), help='Configuration file')
@click.pass_context
def cli(ctx, debug: bool, config: Optional[Path]):
    """vangohear - Bot-free audio transcription CLI for macOS."""
    # Setup logging
    log_level = "DEBUG" if debug else "INFO"
    setup_logging(log_level)
    
    # Load configuration
    settings = Settings.load(config)
    if debug:
        settings.debug = True
        settings.log_level = "DEBUG"
    
    ctx.ensure_object(dict)
    ctx.obj['settings'] = settings

@cli.command()
@click.option('--provider', 
              type=click.Choice(['deepgram', 'whisper']), 
              default='deepgram',
              help='STT provider (deepgram=real-time, whisper=near-real-time)')
@click.option('--lang', 
              type=click.Choice(['auto', 'es', 'en']), 
              default='auto',
              help='Language for transcription')
@click.option('--input', 
              type=click.Choice(['aggregate', 'dual', 'system', 'mic']), 
              default='aggregate',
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
              help='Output directory')
@click.option('--webhook-url',
              help='Webhook URL for real-time segments')
@click.option('--api-key',
              envvar='DEEPGRAM_API_KEY',
              help='API key for STT provider')
@click.option('--whisper-buffer',
              type=float,
              default=2.0,
              help='Buffer duration for Whisper (seconds)')
@click.option('--vad/--no-vad',
              default=True,
              help='Enable/disable voice activity detection')
@click.option('--vad-aggressiveness',
              type=click.IntRange(0, 3),
              default=2,
              help='VAD aggressiveness (0=least, 3=most)')
@click.option('--enable-interventions/--no-interventions',
              default=True,
              help='Enable user interventions during recording')
@click.pass_context
def start(ctx, provider, lang, input, save, session, outdir, webhook_url, api_key, 
          whisper_buffer, vad, vad_aggressiveness, enable_interventions):
    """Start audio capture and transcription."""
    settings: Settings = ctx.obj['settings']
    
    # Override settings with CLI arguments
    if provider:
        settings.stt.provider = provider
    if lang:
        settings.stt.language = lang
    if api_key:
        from pydantic import SecretStr
        settings.stt.api_key = SecretStr(api_key)
    if outdir:
        settings.output.directory = Path(outdir)
    if webhook_url:
        settings.webhook.enabled = True
        settings.webhook.url = webhook_url
    if whisper_buffer:
        settings.stt.whisper_buffer = whisper_buffer
    
    settings.audio.use_vad = vad
    settings.audio.vad_aggressiveness = vad_aggressiveness
    settings.output.save_mode = save
    settings.intervention.enabled = enable_interventions
    
    # Display configuration
    console.print(f"\n🎤 [bold cyan]Starting transcription session:[/bold cyan] {session}")
    console.print(f"   Provider: {provider} {'(real-time)' if provider == 'deepgram' else '(near-real-time)'}")
    console.print(f"   Language: {lang}")
    console.print(f"   Input: {input}")
    console.print(f"   Save mode: {save}")
    console.print(f"   Output: {settings.output.directory / session}")
    console.print(f"   VAD: {'enabled' if vad else 'disabled'} (aggressiveness={vad_aggressiveness})")
    
    if webhook_url:
        console.print(f"   Webhook: {webhook_url}")
    
    if enable_interventions:
        console.print("\n[yellow]Intervention commands available:[/yellow]")
        console.print("   /mark - Add marker")
        console.print("   /correct - Correct last segment")
        console.print("   /clarify - Add clarification")
        console.print("   /note - Add contextual note")
    
    console.print("\n[green]📝 Transcription starting... Press Ctrl+C to stop[/green]\n")
    
    # Run async pipeline
    try:
        asyncio.run(_run_pipeline(settings, session, input))
        console.print("\n[green]✅ Transcription completed successfully[/green]")
    except KeyboardInterrupt:
        console.print("\n\n[yellow]⚠️  Transcription stopped by user[/yellow]")
    except Exception as e:
        console.print(f"\n[red]❌ Error: {e}[/red]", style="bold red")
        if settings.debug:
            console.print_exception()
        sys.exit(1)

@cli.command()
@click.pass_context
def devices(ctx):
    """List available audio devices."""
    console.print("\n[cyan]🔍 Detecting audio devices...[/cyan]\n")
    
    try:
        devices = sd.query_devices()
        
        # Create table
        table = Table(title="Available Audio Devices", show_header=True, header_style="bold magenta")
        table.add_column("ID", style="cyan", width=6)
        table.add_column("Name", style="green")
        table.add_column("Channels", justify="center")
        table.add_column("Type", style="yellow")
        
        for idx, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                device_type = "🎤 Input"
                table.add_row(
                    str(idx),
                    device['name'],
                    str(device['max_input_channels']),
                    device_type
                )
        
        console.print(table)
        
        # Check for aggregate device
        aggregate_found = any("vangohear-aggregate" in d['name'].lower() for d in devices)
        if aggregate_found:
            console.print("\n[green]✅ Aggregate device 'vangohear-aggregate' found![/green]")
        else:
            console.print("\n[yellow]⚠️  Aggregate device not found. Run setup script:[/yellow]")
            console.print("   ./scripts/setup_aggregate_device.sh")
        
    except Exception as e:
        console.print(f"[red]❌ Error detecting devices: {e}[/red]")

@cli.command()
@click.option('--check-ffmpeg', is_flag=True, help='Check FFmpeg installation')
@click.option('--check-blackhole', is_flag=True, help='Check BlackHole installation')
@click.option('--test-aggregate', is_flag=True, help='Test aggregate device')
@click.option('--test-mixing', is_flag=True, help='Test dual-input mixing')
@click.option('--test-vad', is_flag=True, help='Test voice activity detection')
@click.pass_context
def doctor(ctx, check_ffmpeg, check_blackhole, test_aggregate, test_mixing, test_vad):
    """System diagnostics and health check."""
    import subprocess
    import shutil
    
    console.print("\n[cyan]🏥 Running system diagnostics...[/cyan]\n")
    
    all_checks = not any([check_ffmpeg, check_blackhole, test_aggregate, test_mixing, test_vad])
    
    # Check FFmpeg
    if all_checks or check_ffmpeg:
        if shutil.which("ffmpeg"):
            result = subprocess.run(["ffmpeg", "-version"], 
                                  capture_output=True, text=True)
            version = result.stdout.split('\n')[0]
            console.print(f"[green]✅ FFmpeg:[/green] {version}")
        else:
            console.print("[red]❌ FFmpeg:[/red] Not installed")
            console.print("   Install with: brew install ffmpeg")
    
    # Check BlackHole
    if all_checks or check_blackhole:
        result = subprocess.run(["system_profiler", "SPAudioDataType"], 
                              capture_output=True, text=True)
        if "BlackHole" in result.stdout:
            console.print("[green]✅ BlackHole:[/green] Installed")
        else:
            console.print("[red]❌ BlackHole:[/red] Not installed")
            console.print("   Download from: https://existential.audio/blackhole/")
    
    # Test aggregate device
    if all_checks or test_aggregate:
        console.print("\n[cyan]🎤 Testing aggregate device...[/cyan]")
        devices = sd.query_devices()
        aggregate_found = False
        for d in devices:
            if "vangohear-aggregate" in d['name'].lower():
                aggregate_found = True
                console.print(f"[green]✅ Aggregate device:[/green] {d['name']} (ID: {devices.tolist().index(d)})")
                break
        
        if not aggregate_found:
            console.print("[yellow]⚠️  Aggregate device not found[/yellow]")
            console.print("   Create it in Audio MIDI Setup or run setup script")
    
    # Test VAD
    if all_checks or test_vad:
        console.print("\n[cyan]🗣️ Testing voice activity detection...[/cyan]")
        try:
            import webrtcvad
            vad = webrtcvad.Vad(2)
            console.print("[green]✅ WebRTC VAD:[/green] Available")
        except ImportError:
            console.print("[red]❌ WebRTC VAD:[/red] Not installed")
            console.print("   Install with: pip install webrtcvad")
        except Exception as e:
            console.print(f"[red]❌ WebRTC VAD:[/red] {e}")
    
    console.print("\n[cyan]Diagnostics complete![/cyan]")

async def _run_pipeline(settings: Settings, session_title: str, input_mode: str):
    """Run the transcription pipeline."""
    from vangohear.pipeline import TranscriptionPipeline
    
    # Create and run pipeline
    pipeline = TranscriptionPipeline(settings, session_title)
    await pipeline.run(input_mode)

def main():
    """Main entry point."""
    cli()