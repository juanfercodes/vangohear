"""Session management for transcription output."""

import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, List
import yaml

from vangohear.models import SessionMetadata, Transcript, Segment

logger = logging.getLogger(__name__)


class SessionManager:
    """Manage session data and output files."""
    
    def __init__(self, settings, session: SessionMetadata, output_dir: Path):
        """
        Initialize session manager.
        
        Args:
            settings: Application settings
            session: Session metadata
            output_dir: Output directory for session files
        """
        self.settings = settings
        self.session = session
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # File paths
        self.stream_file = self.output_dir / "stream.ndjson"
        self.final_file = self.output_dir / "transcript.json"
        self.yaml_file = self.output_dir / "transcript.yaml"
        self.srt_file = self.output_dir / "transcript.srt"
        self.vtt_file = self.output_dir / "transcript.vtt"
        self.summary_file = self.output_dir / "session_summary.txt"
        
        # Stream writer
        self.stream_writer = None
        if self.settings.output.save_mode in ["stream", "both"]:
            self._init_stream_writer()
    
    def _init_stream_writer(self) -> None:
        """Initialize NDJSON stream writer."""
        try:
            self.stream_writer = open(self.stream_file, "w", encoding="utf-8")
            logger.info(f"Stream writer initialized: {self.stream_file}")
        except Exception as e:
            logger.error(f"Failed to init stream writer: {e}")
    
    async def save_segment(self, segment: Segment) -> None:
        """
        Save a segment to stream file.
        
        Args:
            segment: Segment to save
        """
        if self.stream_writer and self.settings.output.save_mode in ["stream", "both"]:
            try:
                # Write as NDJSON
                segment_data = {
                    "idx": segment.idx,
                    "start": segment.start,
                    "end": segment.end,
                    "text": segment.text,
                    "language": segment.language,
                    "confidence": segment.confidence,
                    "is_final": segment.is_final,
                    "timestamp": datetime.now().isoformat()
                }
                
                json_line = json.dumps(segment_data, ensure_ascii=False)
                self.stream_writer.write(json_line + "\n")
                self.stream_writer.flush()
                
            except Exception as e:
                logger.error(f"Failed to save segment: {e}")
    
    async def save_final_transcript(self, transcript: Transcript) -> None:
        """
        Save final transcript in multiple formats.
        
        Args:
            transcript: Final transcript
        """
        if self.settings.output.save_mode not in ["final", "both"]:
            return
        
        try:
            # Save as JSON
            self._save_json(transcript)
            
            # Save as YAML
            self._save_yaml(transcript)
            
            # Save as SRT
            self._save_srt(transcript.segments)
            
            # Save as WebVTT
            self._save_vtt(transcript.segments)
            
            logger.info(f"Final transcript saved to {self.output_dir}")
            
        except Exception as e:
            logger.error(f"Failed to save final transcript: {e}")
    
    def _save_json(self, transcript: Transcript) -> None:
        """Save transcript as JSON."""
        data = {
            "session": {
                "id": transcript.session.id,
                "title": transcript.session.title,
                "started_at": transcript.session.started_at.isoformat(),
                "ended_at": transcript.session.ended_at.isoformat() if transcript.session.ended_at else None,
                "provider": transcript.session.provider,
                "language_mode": transcript.session.language_mode
            },
            "segments": [
                {
                    "idx": seg.idx,
                    "start": seg.start,
                    "end": seg.end,
                    "text": seg.text,
                    "language": seg.language,
                    "confidence": seg.confidence
                }
                for seg in transcript.segments
            ],
            "statistics": {
                "total_segments": len(transcript.segments),
                "total_duration": self._calculate_duration(transcript.segments),
                "languages": self._get_languages(transcript.segments)
            }
        }
        
        with open(self.final_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def _save_yaml(self, transcript: Transcript) -> None:
        """Save transcript as YAML."""
        data = {
            "session": {
                "id": transcript.session.id,
                "title": transcript.session.title,
                "started_at": transcript.session.started_at.isoformat(),
                "ended_at": transcript.session.ended_at.isoformat() if transcript.session.ended_at else None,
                "provider": transcript.session.provider,
                "language_mode": transcript.session.language_mode
            },
            "segments": [
                {
                    "idx": seg.idx,
                    "time": f"{seg.start} --> {seg.end}",
                    "text": seg.text,
                    "language": seg.language
                }
                for seg in transcript.segments
            ]
        }
        
        with open(self.yaml_file, "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True, sort_keys=False)
    
    def _save_srt(self, segments: List[Segment]) -> None:
        """Save segments as SRT subtitle file."""
        with open(self.srt_file, "w", encoding="utf-8") as f:
            for seg in segments:
                # SRT format
                f.write(f"{seg.idx}\n")
                f.write(f"{self._format_srt_time(seg.start)} --> {self._format_srt_time(seg.end)}\n")
                f.write(f"{seg.text}\n\n")
    
    def _save_vtt(self, segments: List[Segment]) -> None:
        """Save segments as WebVTT subtitle file."""
        with open(self.vtt_file, "w", encoding="utf-8") as f:
            # WebVTT header
            f.write("WEBVTT\n\n")
            
            for seg in segments:
                f.write(f"{seg.start} --> {seg.end}\n")
                f.write(f"{seg.text}\n\n")
    
    def _format_srt_time(self, time_str: str) -> str:
        """Convert HH:MM:SS.mmm to SRT format HH:MM:SS,mmm"""
        return time_str.replace(".", ",")
    
    def _calculate_duration(self, segments: List[Segment]) -> str:
        """Calculate total duration from segments."""
        if not segments:
            return "00:00:00.000"
        return segments[-1].end if segments else "00:00:00.000"
    
    def _get_languages(self, segments: List[Segment]) -> List[str]:
        """Get unique languages from segments."""
        languages = set()
        for seg in segments:
            if seg.language and seg.language != "auto":
                languages.add(seg.language)
        return sorted(list(languages))
    
    def save_summary(self, metrics: dict) -> None:
        """Save session summary."""
        with open(self.summary_file, "w") as f:
            f.write(f"Session: {self.session.title}\n")
            f.write(f"ID: {self.session.id}\n")
            f.write(f"Started: {self.session.started_at}\n")
            f.write(f"Ended: {self.session.ended_at}\n")
            f.write(f"Provider: {self.session.provider}\n")
            f.write(f"Language: {self.session.language_mode}\n")
            f.write(f"\nMetrics:\n")
            for key, value in metrics.items():
                f.write(f"  {key}: {value}\n")
            
            # Add transcript stats if available
            if hasattr(self, "transcript_stats"):
                f.write(f"\nTranscript Statistics:\n")
                for key, value in self.transcript_stats.items():
                    f.write(f"  {key}: {value}\n")
    
    def close(self) -> None:
        """Close all open files."""
        if self.stream_writer:
            self.stream_writer.close()
            self.stream_writer = None
            logger.info("Stream writer closed")