"""Configuration management with Pydantic v2."""

import os
from pathlib import Path
from typing import Dict, Any, Optional, Literal, List
from pydantic import BaseModel, Field, ConfigDict, SecretStr, field_validator
from pydantic_settings import BaseSettings
import yaml

class AudioConfig(BaseModel):
    """Audio capture configuration."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    sample_rate: int = Field(16000, ge=8000, le=48000)
    channels: int = Field(1, ge=1, le=2)
    chunk_duration: float = Field(0.1, gt=0, le=1.0)
    format: str = "s16le"
    
    # VAD settings
    use_vad: bool = True
    vad_aggressiveness: int = Field(2, ge=0, le=3)
    
    # Device preferences
    aggregate_device_name: str = "vangohear-aggregate"
    system_device: str = "BlackHole 2ch"
    mic_device: str = "MacBook Pro Microphone"
    
    # FFmpeg optimization
    use_low_latency: bool = True
    thread_queue_size: int = 512
    
    @property
    def chunk_size(self) -> int:
        """Calculate chunk size in bytes."""
        bytes_per_sample = 2  # 16-bit
        return int(self.sample_rate * self.chunk_duration * self.channels * bytes_per_sample)

class STTConfig(BaseModel):
    """STT provider configuration."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    provider: Literal["deepgram", "whisper"] = "deepgram"
    language: Literal["auto", "es", "en"] = "auto"
    api_key: Optional[SecretStr] = None
    
    # Provider-specific settings
    whisper_model: Literal["tiny", "base", "small", "medium", "large"] = "base"
    whisper_buffer: float = Field(2.0, ge=0.5, le=10.0)
    whisper_device: Literal["auto", "cpu", "cuda"] = "auto"
    whisper_compute_type: Literal["int8", "float16", "float32"] = "int8"
    
    deepgram_model: str = "nova-2"
    deepgram_endpointing: bool = True
    deepgram_punctuate: bool = True
    deepgram_diarize: bool = False
    
    @field_validator("api_key", mode="before")
    @classmethod
    def validate_api_key(cls, v: Optional[str], info) -> Optional[SecretStr]:
        """Load API key from environment if not provided."""
        if v:
            return SecretStr(v)
        
        provider = info.data.get("provider")
        if provider == "deepgram":
            env_key = os.getenv("DEEPGRAM_API_KEY")
            if env_key:
                return SecretStr(env_key)
        return None

class WebhookConfig(BaseModel):
    """Webhook configuration."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    enabled: bool = False
    url: Optional[str] = None
    headers: Dict[str, str] = Field(default_factory=dict)
    
    # Reliability settings
    retry_count: int = Field(3, ge=0, le=10)
    timeout: float = Field(5.0, gt=0, le=30.0)
    max_concurrent: int = Field(5, ge=1, le=20)
    use_jitter: bool = True
    
    # Idempotency
    use_idempotency_keys: bool = True
    
    # Optional persistence
    persist_queue: bool = False
    queue_db_path: Optional[Path] = None

class OutputConfig(BaseModel):
    """Output configuration."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    directory: Path = Field(default_factory=lambda: Path("sessions"))
    save_mode: Literal["stream", "final", "both"] = "both"
    formats: List[Literal["yaml", "ndjson", "srt", "vtt"]] = Field(
        default_factory=lambda: ["yaml", "ndjson", "srt", "vtt"]
    )
    
    # File organization
    use_timestamp_prefix: bool = True
    sanitize_filenames: bool = True
    
    @field_validator("directory", mode="before")
    @classmethod
    def expand_path(cls, v: Any) -> Path:
        """Expand user paths."""
        if isinstance(v, str):
            v = Path(v)
        if isinstance(v, Path):
            return v.expanduser().resolve()
        return v

class PipelineConfig(BaseModel):
    """Pipeline configuration."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    # Backpressure settings
    audio_queue_size: int = Field(100, ge=10, le=1000)
    drop_on_full: bool = False
    
    # Metrics
    enable_metrics: bool = True
    metrics_interval: float = Field(5.0, gt=0)
    
    # Graceful shutdown
    shutdown_timeout: float = Field(30.0, gt=0)

class InterventionConfig(BaseModel):
    """User intervention configuration."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    enabled: bool = True
    commands: Dict[str, str] = Field(default_factory=lambda: {
        "mark": "/mark",
        "correct": "/correct",
        "clarify": "/clarify",
        "note": "/note",
    })

class Settings(BaseSettings):
    """Main application settings."""
    
    model_config = ConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="VANGOHEAR_",
        case_sensitive=False,
        validate_assignment=True,
        extra="ignore"
    )
    
    # Component configs
    audio: AudioConfig = Field(default_factory=AudioConfig)
    stt: STTConfig = Field(default_factory=STTConfig)
    webhook: WebhookConfig = Field(default_factory=WebhookConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    pipeline: PipelineConfig = Field(default_factory=PipelineConfig)
    intervention: InterventionConfig = Field(default_factory=InterventionConfig)
    
    # Global settings
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    config_file: Optional[Path] = None
    
    @classmethod
    def from_yaml(cls, path: Path) -> "Settings":
        """Load settings from YAML file."""
        with open(path, "r") as f:
            data = yaml.safe_load(f)
        return cls(**data)
    
    def to_yaml(self, path: Path) -> None:
        """Save settings to YAML file."""
        data = self.model_dump(exclude_none=True, exclude_unset=False)
        
        # Convert SecretStr to string for YAML
        if data.get("stt", {}).get("api_key"):
            data["stt"]["api_key"] = "***REDACTED***"
        
        with open(path, "w") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)
    
    @classmethod
    def load(cls, config_file: Optional[Path] = None) -> "Settings":
        """Load settings from file or environment."""
        # Try loading from file first
        if config_file and config_file.exists():
            return cls.from_yaml(config_file)
        
        # Check default locations
        default_locations = [
            Path.home() / ".config" / "vangohear" / "config.yaml",
            Path("config.yaml"),
        ]
        
        for location in default_locations:
            if location.exists():
                return cls.from_yaml(location)
        
        # Fall back to environment/defaults
        return cls()