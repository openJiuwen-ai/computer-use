"""Agent-independent, synchronous desktop interface with continuous observation."""

from .desktop import Observation, Screenshot
from .protocol import Action, parse
from .runtime import Event, Receipt, Runtime

__all__ = ["Action", "Event", "Observation", "Receipt", "Runtime", "Screenshot", "parse"]
