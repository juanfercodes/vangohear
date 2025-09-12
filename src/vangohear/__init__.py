"""vangohear - Bot-free audio transcription CLI for macOS."""

__version__ = "0.1.0"
__author__ = "VangoHear Team"

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .config import Settings
    from .models import SessionMetadata, Segment, Transcript

__all__ = [
    "__version__",
    "Settings",
    "SessionMetadata",
    "Segment",
    "Transcript",
]