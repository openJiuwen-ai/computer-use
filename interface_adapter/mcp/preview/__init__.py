"""Read-only live window preview for one desktop session."""

from .sdk import window_preview
from .stream import PreviewStream

__all__ = ["PreviewStream", "window_preview"]
