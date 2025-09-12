# 04 - Data Pipeline & Serialization

## Overview
Efficient data serialization pipeline supporting streaming (NDJSON), final output (YAML), and subtitle formats (SRT/VTT).

## Data Models

### Core Structures
```python
# src/vangohear/models.py
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

@dataclass
class SessionMetadata:
    """Session metadata information"""
    id: str
    title: str
    started_at: datetime
    ended_at: Optional[datetime] = None
    provider: str = "deepgram"
    language_mode: str = "auto"
    audio_config: Dict[str, Any] = field(default_factory=dict)
    participants: List[str] = field(default_factory=list)
    notes: Optional[str] = None
    
@dataclass
class Segment:
    """Transcript segment"""
    idx: int
    start: str  # HH:MM:SS.mmm format
    end: str
    text: str
    language: str = "unknown"
    speaker: Optional[str] = None
    confidence: float = 0.0
    
    @property
    def duration(self) -> float:
        """Calculate segment duration in seconds"""
        return self._parse_time(self.end) - self._parse_time(self.start)
    
    def _parse_time(self, time_str: str) -> float:
        """Parse HH:MM:SS.mmm to seconds"""
        parts = time_str.split(':')
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = float(parts[2])
        return hours * 3600 + minutes * 60 + seconds

@dataclass
class Transcript:
    """Complete transcript"""
    session: SessionMetadata
    segments: List[Segment]
    summary: Optional[str] = None
    action_items: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization"""
        return {
            "session": asdict(self.session),
            "segments": [asdict(s) for s in self.segments],
            "summary": self.summary,
            "action_items": self.action_items
        }
```

## Serializers

### NDJSON Streaming
```python
# src/vangohear/serializers/ndjson.py
import json
import asyncio
from pathlib import Path
from typing import AsyncIterator, Optional
from datetime import datetime
import aiofiles

class NDJSONWriter:
    """Streaming NDJSON writer for real-time segments"""
    
    def __init__(self, output_path: Path):
        self.output_path = output_path
        self.file_handle = None
        self.segment_count = 0
        
    async def __aenter__(self):
        """Async context manager entry"""
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.file_handle = await aiofiles.open(self.output_path, 'a')
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.file_handle:
            await self.file_handle.close()
    
    async def write_segment(self, segment: Segment) -> None:
        """Write single segment to NDJSON"""
        data = {
            "timestamp": datetime.now().isoformat(),
            "segment": asdict(segment)
        }
        line = json.dumps(data, ensure_ascii=False) + "\n"
        await self.file_handle.write(line)
        await self.file_handle.flush()  # Ensure immediate write
        self.segment_count += 1
    
    async def write_metadata(self, metadata: SessionMetadata) -> None:
        """Write session metadata as first line"""
        data = {
            "type": "metadata",
            "timestamp": datetime.now().isoformat(),
            "session": asdict(metadata)
        }
        line = json.dumps(data, ensure_ascii=False) + "\n"
        await self.file_handle.write(line)
        await self.file_handle.flush()
```

### YAML Final Output
```python
# src/vangohear/serializers/yaml.py
import yaml
from pathlib import Path
from typing import Dict, Any, List
from datetime import datetime

class YAMLWriter:
    """YAML writer for final transcript output"""
    
    @staticmethod
    def write_transcript(transcript: Transcript, output_path: Path) -> None:
        """Write complete transcript to YAML"""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Custom YAML representers for better formatting
        def datetime_representer(dumper, data):
            return dumper.represent_scalar('tag:yaml.org,2002:str', 
                                          data.isoformat())
        
        yaml.add_representer(datetime, datetime_representer)
        
        # Structure for readable YAML
        data = {
            "session": {
                "id": transcript.session.id,
                "title": transcript.session.title,
                "started_at": transcript.session.started_at.isoformat(),
                "ended_at": transcript.session.ended_at.isoformat() if transcript.session.ended_at else None,
                "duration": str(transcript.session.ended_at - transcript.session.started_at) if transcript.session.ended_at else None,
                "provider": transcript.session.provider,
                "language_mode": transcript.session.language_mode,
                "audio_config": transcript.session.audio_config
            },
            "metadata": {
                "participants": transcript.session.participants,
                "notes": transcript.session.notes,
                "total_segments": len(transcript.segments),
                "languages_detected": list(set(s.language for s in transcript.segments))
            },
            "segments": [
                {
                    "idx": s.idx,
                    "time": f"{s.start} → {s.end}",
                    "speaker": s.speaker,
                    "lang": s.language,
                    "confidence": round(s.confidence, 3),
                    "text": s.text
                }
                for s in transcript.segments
            ],
            "summary": transcript.summary,
            "action_items": transcript.action_items
        }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            yaml.dump(data, f, 
                     default_flow_style=False, 
                     allow_unicode=True,
                     sort_keys=False,
                     width=120)
    
    @staticmethod
    def write_streaming(segments: List[Segment], output_path: Path) -> None:
        """Write segments in streaming YAML format (multi-doc)"""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'a', encoding='utf-8') as f:
            for segment in segments:
                # Each segment as separate YAML document
                f.write("---\n")
                yaml.dump({
                    "segment": asdict(segment),
                    "timestamp": datetime.now().isoformat()
                }, f, default_flow_style=False, allow_unicode=True)
                f.write("\n")
```

### Subtitle Generation
```python
# src/vangohear/serializers/subtitles.py
from pathlib import Path
from typing import List
import re

class SubtitleWriter:
    """Generate SRT and VTT subtitle files"""
    
    @staticmethod
    def write_srt(segments: List[Segment], output_path: Path) -> None:
        """Write SRT subtitle file"""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            for i, segment in enumerate(segments, 1):
                # SRT format:
                # 1
                # 00:00:01,234 --> 00:00:05,678
                # Hello everyone
                f.write(f"{i}\n")
                start_srt = segment.start.replace('.', ',')
                end_srt = segment.end.replace('.', ',')
                f.write(f"{start_srt} --> {end_srt}\n")
                f.write(f"{segment.text}\n\n")
    
    @staticmethod
    def write_vtt(segments: List[Segment], output_path: Path) -> None:
        """Write WebVTT subtitle file"""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            # VTT header
            f.write("WEBVTT\n\n")
            
            for segment in segments:
                # VTT format:
                # 00:00:01.234 --> 00:00:05.678
                # Hello everyone
                f.write(f"{segment.start} --> {segment.end}\n")
                
                # Add speaker label if available
                if segment.speaker:
                    f.write(f"<v {segment.speaker}>{segment.text}</v>\n\n")
                else:
                    f.write(f"{segment.text}\n\n")
    
    @staticmethod
    def format_time(seconds: float, format_type: str = "srt") -> str:
        """Format seconds to SRT/VTT timestamp"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        
        if format_type == "srt":
            return f"{hours:02d}:{minutes:02d}:{secs:06.3f}".replace('.', ',')
        else:  # vtt
            return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"
```

## Session Management

```python
# src/vangohear/session.py
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Optional, AsyncIterator
import logging

from .models import SessionMetadata, Segment, Transcript
from .serializers.ndjson import NDJSONWriter
from .serializers.yaml import YAMLWriter
from .serializers.subtitles import SubtitleWriter

logger = logging.getLogger(__name__)

class SessionManager:
    """Manage transcription session and outputs"""
    
    def __init__(self, 
                 session_title: str,
                 output_dir: Path = Path("sessions"),
                 save_mode: str = "both"):
        """
        Initialize session manager
        
        Args:
            session_title: Human-readable session title
            output_dir: Base output directory
            save_mode: "stream", "final", or "both"
        """
        self.session_title = session_title
        self.save_mode = save_mode
        
        # Generate session ID and paths
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        safe_title = re.sub(r'[^\w\s-]', '', session_title.lower())
        safe_title = re.sub(r'[-\s]+', '-', safe_title)
        
        self.session_id = f"{timestamp}-{safe_title}"
        self.session_dir = output_dir / self.session_id
        
        # Initialize metadata
        self.metadata = SessionMetadata(
            id=self.session_id,
            title=session_title,
            started_at=datetime.now()
        )
        
        # Storage
        self.segments: List[Segment] = []
        self.ndjson_writer: Optional[NDJSONWriter] = None
        
    async def start(self) -> None:
        """Start session and initialize writers"""
        self.session_dir.mkdir(parents=True, exist_ok=True)
        
        if self.save_mode in ["stream", "both"]:
            self.ndjson_writer = NDJSONWriter(
                self.session_dir / "segments.ndjson"
            )
            await self.ndjson_writer.__aenter__()
            await self.ndjson_writer.write_metadata(self.metadata)
        
        logger.info(f"Started session: {self.session_id}")
    
    async def add_segment(self, segment: Segment) -> None:
        """Add new transcript segment"""
        self.segments.append(segment)
        
        # Stream to NDJSON if enabled
        if self.ndjson_writer:
            await self.ndjson_writer.write_segment(segment)
        
        # Also write to streaming YAML if configured
        if self.save_mode in ["stream", "both"]:
            YAMLWriter.write_streaming(
                [segment],
                self.session_dir / "stream.yaml"
            )
    
    async def finish(self) -> Transcript:
        """Finish session and write final outputs"""
        self.metadata.ended_at = datetime.now()
        
        # Close streaming writer
        if self.ndjson_writer:
            await self.ndjson_writer.__aexit__(None, None, None)
        
        # Create transcript object
        transcript = Transcript(
            session=self.metadata,
            segments=self.segments
        )
        
        # Write final outputs
        if self.save_mode in ["final", "both"]:
            # YAML transcript
            YAMLWriter.write_transcript(
                transcript,
                self.session_dir / "transcript.yaml"
            )
            
            # Subtitles
            if self.segments:
                SubtitleWriter.write_srt(
                    self.segments,
                    self.session_dir / "transcript.srt"
                )
                SubtitleWriter.write_vtt(
                    self.segments,
                    self.session_dir / "transcript.vtt"
                )
        
        logger.info(f"Finished session: {self.session_id}")
        logger.info(f"Output directory: {self.session_dir}")
        
        return transcript
```

## Pipeline Integration

```python
# src/vangohear/pipeline.py
import asyncio
from typing import AsyncIterator
import logging

from .audio.capture import AudioCapture
from .stt.factory import STTFactory
from .session import SessionManager
from .models import Segment

logger = logging.getLogger(__name__)

class TranscriptionPipeline:
    """Main pipeline orchestrating audio → STT → serialization"""
    
    def __init__(self, audio_capture, stt_provider, session_manager):
        self.audio = audio_capture
        self.stt = stt_provider
        self.session = session_manager
        self.segment_idx = 0
        
    async def run(self) -> None:
        """Run complete transcription pipeline"""
        try:
            # Start session
            await self.session.start()
            
            # Connect STT provider
            await self.stt.connect()
            
            # Process audio stream
            async for audio_chunk in self.audio.start():
                async for transcript_segment in self.stt.process_audio(audio_chunk):
                    # Convert to our segment format
                    self.segment_idx += 1
                    segment = Segment(
                        idx=self.segment_idx,
                        start=self._format_time(transcript_segment.start_time),
                        end=self._format_time(transcript_segment.end_time),
                        text=transcript_segment.text,
                        language=transcript_segment.language,
                        speaker=transcript_segment.speaker,
                        confidence=transcript_segment.confidence
                    )
                    
                    # Add to session
                    await self.session.add_segment(segment)
                    
                    # Log progress
                    logger.info(f"[{segment.language}] {segment.text}")
                    
        except KeyboardInterrupt:
            logger.info("Transcription interrupted by user")
        finally:
            # Clean shutdown
            await self.stt.disconnect()
            transcript = await self.session.finish()
            logger.info(f"Total segments: {len(transcript.segments)}")
    
    def _format_time(self, seconds: float) -> str:
        """Format seconds to HH:MM:SS.mmm"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"
```

## Testing
```python
# tests/test_serializers.py
import pytest
from pathlib import Path
from vangohear.models import Segment, SessionMetadata, Transcript
from vangohear.serializers.yaml import YAMLWriter

def test_yaml_writer(tmp_path):
    """Test YAML serialization"""
    transcript = Transcript(
        session=SessionMetadata(
            id="test-session",
            title="Test Session",
            started_at=datetime.now()
        ),
        segments=[
            Segment(
                idx=1,
                start="00:00:01.234",
                end="00:00:05.678",
                text="Hello world",
                language="en"
            )
        ]
    )
    
    output_path = tmp_path / "test.yaml"
    YAMLWriter.write_transcript(transcript, output_path)
    
    assert output_path.exists()
    # Verify content structure
    with open(output_path) as f:
        data = yaml.safe_load(f)
        assert data["session"]["id"] == "test-session"
        assert len(data["segments"]) == 1
```

## Next Steps
1. Implement serializers
2. Create session manager
3. Test with real transcript data
4. Move to `05-cli-interface.md`

---
**Status**: 🔵 Ready for Implementation
**Dependencies**: pyyaml, aiofiles
**Estimated Time**: 2 days