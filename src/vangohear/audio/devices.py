"""Audio device management using sounddevice."""

import sounddevice as sd
import subprocess
import re
import logging
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class AudioDevice:
    """Audio device information."""
    index: int  # sounddevice index
    name: str
    channels_in: int
    channels_out: int
    sample_rate: float
    is_default: bool = False
    ffmpeg_index: Optional[int] = None  # AVFoundation index for FFmpeg
    
    @property
    def is_input(self) -> bool:
        """Check if device has input channels."""
        return self.channels_in > 0
    
    @property
    def is_output(self) -> bool:
        """Check if device has output channels."""
        return self.channels_out > 0
    
    @property
    def capture_index(self) -> int:
        """Get the index to use for audio capture (FFmpeg AVFoundation)."""
        return self.ffmpeg_index if self.ffmpeg_index is not None else self.index

class DeviceManager:
    """Manage audio input devices."""
    
    @staticmethod
    def get_ffmpeg_devices() -> Dict[str, int]:
        """
        Get FFmpeg AVFoundation audio device indices.
        
        Returns:
            Dict mapping device names to AVFoundation indices
        """
        devices = {}
        try:
            # Query FFmpeg for AVFoundation devices
            result = subprocess.run(
                ["ffmpeg", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            # Parse audio devices from stderr (FFmpeg outputs to stderr)
            audio_section = False
            for line in result.stderr.split('\n'):
                if "AVFoundation audio devices:" in line:
                    audio_section = True
                    continue
                elif audio_section:
                    # Check if we're still in the audio device section
                    if '[AVFoundation indev' in line and ']' in line:
                        # Parse device line: [AVFoundation indev @ 0x...] [0] Device Name
                        # Extract the device index and name
                        parts = line.split(']')
                        if len(parts) >= 3:
                            # Second part should contain [idx]
                            idx_part = parts[1].strip()
                            if idx_part.startswith('['):
                                idx_str = idx_part[1:]
                                if idx_str.isdigit():
                                    idx = int(idx_str)
                                    name = parts[2].strip()
                                    devices[name] = idx
                                    logger.debug(f"FFmpeg audio device [{idx}]: {name}")
                    else:
                        # End of audio devices section
                        break
        
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as e:
            logger.warning(f"Failed to get FFmpeg devices: {e}")
        except Exception as e:
            logger.error(f"Error parsing FFmpeg devices: {e}")
        
        return devices
    
    @staticmethod
    def list_devices() -> List[AudioDevice]:
        """
        List available audio devices using sounddevice with FFmpeg mapping.
        
        Returns:
            List of AudioDevice objects with both sounddevice and FFmpeg indices
        """
        # Get FFmpeg device mappings
        ffmpeg_devices = DeviceManager.get_ffmpeg_devices()
        
        devices = []
        device_list = sd.query_devices()
        default_input = sd.default.device[0] if sd.default.device else None
        default_output = sd.default.device[1] if sd.default.device else None
        
        for idx, device in enumerate(device_list):
            is_default = (idx == default_input) or (idx == default_output)
            
            # Find corresponding FFmpeg index
            ffmpeg_idx = ffmpeg_devices.get(device['name'])
            
            audio_device = AudioDevice(
                index=idx,
                name=device['name'],
                channels_in=device['max_input_channels'],
                channels_out=device['max_output_channels'],
                sample_rate=device['default_samplerate'],
                is_default=is_default,
                ffmpeg_index=ffmpeg_idx
            )
            devices.append(audio_device)
            
            if audio_device.is_input:
                logger.debug(f"Found input device [{idx}]: {device['name']} ({device['max_input_channels']} channels, FFmpeg idx: {ffmpeg_idx})")
        
        return devices
    
    @staticmethod
    def find_device(name_pattern: str, input_only: bool = True) -> Optional[AudioDevice]:
        """
        Find a device by name pattern.
        
        Args:
            name_pattern: Pattern to search for in device name
            input_only: Only search input devices
        
        Returns:
            First matching AudioDevice or None
        """
        devices = DeviceManager.list_devices()
        
        for device in devices:
            if input_only and not device.is_input:
                continue
            
            if name_pattern.lower() in device.name.lower():
                logger.info(f"Found device: {device.name} (ID: {device.index})")
                return device
        
        logger.warning(f"Device not found: {name_pattern}")
        return None
    
    @staticmethod
    def find_aggregate_device(name: str = "vangohear-aggregate") -> Optional[AudioDevice]:
        """
        Find the aggregate device for system+mic capture.
        
        Args:
            name: Name of the aggregate device
        
        Returns:
            AudioDevice if found, None otherwise
        """
        device = DeviceManager.find_device(name, input_only=True)
        
        if device:
            logger.info(f"Aggregate device found: {device.name} (ID: {device.index})")
        else:
            logger.warning(f"Aggregate device '{name}' not found. Please create it in Audio MIDI Setup.")
            logger.warning("Instructions: Open Audio MIDI Setup > Click '+' > Create Aggregate Device")
            logger.warning("Include both BlackHole 2ch and your microphone in the aggregate")
        
        return device
    
    @staticmethod
    def get_ffmpeg_device_string(device: AudioDevice) -> str:
        """
        Convert device to FFmpeg input string.
        
        Args:
            device: AudioDevice object
        
        Returns:
            FFmpeg device string (e.g., ":0")
        """
        # For audio-only input in AVFoundation
        return f":{device.index}"
    
    @staticmethod
    def get_dual_input_devices(
        system_name: str = "BlackHole 2ch",
        mic_name: str = "MacBook Pro Microphone"
    ) -> Tuple[Optional[AudioDevice], Optional[AudioDevice]]:
        """
        Get separate system and microphone devices for dual-input mixing.
        
        Args:
            system_name: Name pattern for system audio device
            mic_name: Name pattern for microphone device
        
        Returns:
            Tuple of (system_device, mic_device)
        """
        system_device = DeviceManager.find_device(system_name, input_only=True)
        mic_device = DeviceManager.find_device(mic_name, input_only=True)
        
        if not system_device:
            logger.error(f"System audio device not found: {system_name}")
            logger.info("Please install BlackHole: brew install blackhole-2ch")
        
        if not mic_device:
            logger.error(f"Microphone device not found: {mic_name}")
            logger.info("Check System Preferences > Security & Privacy > Microphone")
        
        return system_device, mic_device
    
    @staticmethod
    def validate_setup() -> Dict[str, bool]:
        """
        Validate audio setup for vangohear.
        
        Returns:
            Dictionary with validation results
        """
        results = {
            "blackhole_found": False,
            "microphone_found": False,
            "aggregate_found": False,
            "ffmpeg_available": False,
        }
        
        # Check for BlackHole
        if DeviceManager.find_device("BlackHole"):
            results["blackhole_found"] = True
        
        # Check for microphone
        if DeviceManager.find_device("Microphone"):
            results["microphone_found"] = True
        
        # Check for aggregate device
        if DeviceManager.find_aggregate_device():
            results["aggregate_found"] = True
        
        # Check FFmpeg
        import shutil
        if shutil.which("ffmpeg"):
            results["ffmpeg_available"] = True
        
        return results