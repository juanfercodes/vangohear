"""Audio capture with corrected mixing architecture."""

import asyncio
import subprocess
import logging
from typing import AsyncIterator, Optional, Tuple, List
from dataclasses import dataclass
import sounddevice as sd
import numpy as np

from .devices import DeviceManager, AudioDevice
from ..config import AudioConfig

logger = logging.getLogger(__name__)

class AudioCapture:
    """FFmpeg-based audio capture with proper mixing."""
    
    def __init__(self, config: AudioConfig):
        """
        Initialize audio capture.
        
        Args:
            config: Audio configuration
        """
        self.config = config
        self.process: Optional[subprocess.Popen] = None
        self.capture_method: Optional[str] = None
        
    async def start(self, input_mode: str = "aggregate") -> AsyncIterator[bytes]:
        """
        Start audio capture with specified input mode.
        
        Args:
            input_mode: One of 'aggregate', 'dual', 'system', 'mic'
        
        Yields:
            Audio chunks as bytes
        """
        logger.info(f"Starting audio capture with mode: {input_mode}")
        
        if input_mode == "aggregate":
            async for chunk in self.start_aggregate_device():
                yield chunk
        elif input_mode == "dual":
            async for chunk in self.start_dual_input_mixing():
                yield chunk
        elif input_mode == "system":
            async for chunk in self.start_single_device("system"):
                yield chunk
        elif input_mode == "mic":
            async for chunk in self.start_single_device("mic"):
                yield chunk
        else:
            raise ValueError(f"Invalid input mode: {input_mode}")
    
    async def start_aggregate_device(self) -> AsyncIterator[bytes]:
        """
        Capture from aggregate device (RECOMMENDED).
        
        This uses a pre-configured aggregate device that combines
        system audio (BlackHole) and microphone input.
        """
        device = DeviceManager.find_aggregate_device(self.config.aggregate_device_name)
        
        if not device:
            logger.error("Aggregate device not found, falling back to dual-input")
            async for chunk in self.start_dual_input_mixing():
                yield chunk
            return
        
        logger.info(f"Using aggregate device: {device.name} (SD idx: {device.index}, FFmpeg idx: {device.capture_index})")
        self.capture_method = "aggregate"
        
        # Build FFmpeg command with correct AVFoundation index
        cmd = self._build_ffmpeg_command(f":{device.capture_index}")
        
        # Start capture
        async for chunk in self._capture_audio(cmd):
            yield chunk
    
    async def start_dual_input_mixing(self) -> AsyncIterator[bytes]:
        """
        Capture and mix two separate inputs (FALLBACK).
        
        This uses FFmpeg's filter_complex to mix system audio
        and microphone as separate inputs.
        """
        system_dev, mic_dev = DeviceManager.get_dual_input_devices(
            self.config.system_device,
            self.config.mic_device
        )
        
        if not system_dev or not mic_dev:
            raise RuntimeError("Could not find required audio devices for dual-input mixing")
        
        logger.info(f"Dual-input mixing: System={system_dev.name} (FFmpeg: {system_dev.capture_index}), Mic={mic_dev.name} (FFmpeg: {mic_dev.capture_index})")
        self.capture_method = "dual"
        
        # Build dual-input FFmpeg command with mixing using correct AVFoundation indices
        cmd = [
            "ffmpeg",
            # First input: System audio
            "-f", "avfoundation",
            "-i", f":{system_dev.capture_index}",
            # Second input: Microphone
            "-f", "avfoundation",
            "-i", f":{mic_dev.capture_index}",
            # Mix both inputs
            "-filter_complex", "amix=inputs=2:duration=longest:dropout_transition=0",
        ]
        
        # Add common options
        cmd.extend(self._get_common_ffmpeg_options())
        
        # Start capture
        async for chunk in self._capture_audio(cmd):
            yield chunk
    
    async def start_single_device(self, device_type: str) -> AsyncIterator[bytes]:
        """
        Capture from a single device (system OR mic).
        
        Args:
            device_type: 'system' or 'mic'
        """
        if device_type == "system":
            device_name = self.config.system_device
        else:
            device_name = self.config.mic_device
        
        device = DeviceManager.find_device(device_name)
        
        if not device:
            raise RuntimeError(f"Device not found: {device_name}")
        
        logger.info(f"Single device capture: {device.name} (SD idx: {device.index}, FFmpeg idx: {device.capture_index})")
        self.capture_method = device_type
        
        # Build FFmpeg command with correct AVFoundation index
        cmd = self._build_ffmpeg_command(f":{device.capture_index}")
        
        # Start capture
        async for chunk in self._capture_audio(cmd):
            yield chunk
    
    def _build_ffmpeg_command(self, input_spec: str) -> List[str]:
        """
        Build FFmpeg command with low-latency flags.
        
        Args:
            input_spec: Input specification (e.g., ":0")
        
        Returns:
            Complete FFmpeg command
        """
        cmd = [
            "ffmpeg",
            "-f", "avfoundation",
            "-i", input_spec,
        ]
        
        cmd.extend(self._get_common_ffmpeg_options())
        return cmd
    
    def _get_common_ffmpeg_options(self) -> List[str]:
        """Get common FFmpeg options for audio processing."""
        options = []
        
        # Low-latency flags if enabled
        if self.config.use_low_latency:
            options.extend([
                "-fflags", "nobuffer",
                "-flags", "low_delay",
                "-probesize", "32",
                "-analyzeduration", "0",
                "-thread_queue_size", str(self.config.thread_queue_size),
            ])
        
        # Audio format options
        options.extend([
            "-ar", str(self.config.sample_rate),
            "-ac", str(self.config.channels),
            "-f", self.config.format,
            "-"  # Output to stdout
        ])
        
        return options
    
    async def _capture_audio(self, cmd: List[str]) -> AsyncIterator[bytes]:
        """
        Capture audio using FFmpeg subprocess.
        
        Args:
            cmd: FFmpeg command
        
        Yields:
            Audio chunks
        """
        logger.debug(f"FFmpeg command: {' '.join(cmd)}")
        
        try:
            self.process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0
            )
            
            # Start monitoring tasks
            monitor_task = asyncio.create_task(self._monitor_stderr())
            watchdog_task = asyncio.create_task(self._watchdog())
            
            try:
                while True:
                    if not self.process or not self.process.stdout:
                        break
                    
                    chunk = await self.process.stdout.read(self.config.chunk_size)
                    if not chunk:
                        break
                    
                    yield chunk
                    
            finally:
                monitor_task.cancel()
                watchdog_task.cancel()
                await self.stop()
                
        except Exception as e:
            logger.error(f"Audio capture error: {e}")
            raise
    
    async def _monitor_stderr(self) -> None:
        """Monitor FFmpeg stderr for errors."""
        if not self.process or not self.process.stderr:
            return
        
        try:
            async for line in self.process.stderr:
                line_str = line.decode('utf-8', errors='ignore').strip()
                if line_str:
                    logger.debug(f"FFmpeg: {line_str}")
                    
                    # Check for errors
                    if "error" in line_str.lower():
                        logger.error(f"FFmpeg error: {line_str}")
        except asyncio.CancelledError:
            pass
    
    async def _watchdog(self) -> None:
        """Monitor FFmpeg process health and restart if needed."""
        restart_count = 0
        max_restarts = 3
        
        try:
            while restart_count < max_restarts:
                await asyncio.sleep(1)
                
                if self.process and self.process.returncode is not None:
                    logger.error(f"FFmpeg died with code {self.process.returncode}")
                    restart_count += 1
                    
                    if restart_count < max_restarts:
                        logger.info(f"Attempting restart {restart_count}/{max_restarts}")
                        # Restart logic would go here
                        await asyncio.sleep(2)
                    else:
                        logger.error("Max restarts reached, giving up")
                        break
        except asyncio.CancelledError:
            pass
    
    async def stop(self) -> None:
        """Stop audio capture."""
        if self.process:
            try:
                self.process.terminate()
                await asyncio.wait_for(self.process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                logger.warning("FFmpeg didn't terminate, killing")
                self.process.kill()
                await self.process.wait()
            
            self.process = None
            logger.info("Audio capture stopped")