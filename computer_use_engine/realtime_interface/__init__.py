"""Agent-independent, synchronous desktop interface with continuous observation."""

from .desktop import Observation, Screenshot
from .protocol import Action, parse
from .runtime import MENU_SETTLE_MS, Event, Receipt, Runtime

__all__ = ["MENU_SETTLE_MS", "Action", "Event", "Observation", "Receipt", "Runtime", "Screenshot", "parse"]
