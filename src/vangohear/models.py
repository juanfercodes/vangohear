"""Data models for vangohear."""

from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict

class Language(str, Enum):
    """Supported languages."""
    AUTO = "auto"
    SPANISH = "es"
    ENGLISH = "en"
    
class STTProvider(str, Enum):
    """STT provider types."""
    DEEPGRAM = "deepgram"
    WHISPER = "whisper"

class InterventionType(str, Enum):
    """User intervention types."""
    MARKER = "marker"
    CORRECTION = "correction"
    CLARIFICATION = "clarification"
    NOTE = "note"

@dataclass
class SessionMetadata:
    """Session metadata information."""
    id: str
    title: str
    started_at: datetime
    ended_at: Optional[datetime] = None
    provider: str = "deepgram"
    language_mode: str = "auto"
    audio_config: Dict[str, Any] = field(default_factory=dict)
    participants: List[str] = field(default_factory=list)
    notes: Optional[str] = None
    interventions: List["Intervention"] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        data = asdict(self)
        # Convert datetime objects
        data["started_at"] = self.started_at.isoformat()
        if self.ended_at:
            data["ended_at"] = self.ended_at.isoformat()
        return data

@dataclass
class Segment:
    """Transcript segment."""
    idx: int
    start: str  # HH:MM:SS.mmm format
    end: str
    text: str
    language: str = "unknown"
    speaker: Optional[str] = None
    confidence: float = 0.0
    
    @property
    def duration(self) -> float:
        """Calculate segment duration in seconds."""
        return self._parse_time(self.end) - self._parse_time(self.start)
    
    def _parse_time(self, time_str: str) -> float:
        """Parse HH:MM:SS.mmm to seconds."""
        parts = time_str.split(':')
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = float(parts[2])
        return hours * 3600 + minutes * 60 + seconds
    
    @staticmethod
    def format_time(seconds: float) -> str:
        """Format seconds to HH:MM:SS.mmm."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)

@dataclass
class Intervention:
    """User intervention during transcription."""
    timestamp: datetime
    type: InterventionType
    text: str
    segment_idx: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "timestamp": self.timestamp.isoformat(),
            "type": self.type.value,
            "text": self.text,
            "segment_idx": self.segment_idx,
        }

@dataclass
class Transcript:
    """Complete transcript."""
    session: SessionMetadata
    segments: List[Segment]
    summary: Optional[str] = None
    action_items: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "session": self.session.to_dict(),
            "segments": [s.to_dict() for s in self.segments],
            "summary": self.summary,
            "action_items": self.action_items
        }
    
    @property
    def total_duration(self) -> float:
        """Calculate total duration in seconds."""
        if not self.segments:
            return 0.0
        last_segment = self.segments[-1]
        return last_segment._parse_time(last_segment.end)
    
    @property
    def languages_detected(self) -> List[str]:
        """Get unique languages detected."""
        return list(set(s.language for s in self.segments if s.language != "unknown"))

class TranscriptSegment(BaseModel):
    """STT provider transcript segment (Pydantic model)."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    text: str
    start_time: float
    end_time: float
    language: str = "unknown"
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    speaker: Optional[str] = None
    words: Optional[List[Dict[str, Any]]] = None
    
    def to_segment(self, idx: int) -> Segment:
        """Convert to Segment dataclass."""
        return Segment(
            idx=idx,
            start=Segment.format_time(self.start_time),
            end=Segment.format_time(self.end_time),
            text=self.text,
            language=self.language,
            speaker=self.speaker,
            confidence=self.confidence
        )

class WebhookPayload(BaseModel):
    """Webhook payload structure."""
    
    model_config = ConfigDict(validate_assignment=True)
    
    event: str
    timestamp: datetime
    session_id: str
    data: Dict[str, Any]
    idempotency_key: Optional[str] = None
    
    def to_json_dict(self) -> Dict[str, Any]:
        """Convert to JSON-serializable dictionary."""
        return {
            "event": self.event,
            "timestamp": self.timestamp.isoformat(),
            "session_id": self.session_id,
            "data": self.data,
            "idempotency_key": self.idempotency_key,
        }