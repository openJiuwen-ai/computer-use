"""Serial desktop agent. Importing the package starts no services."""

POLICY = "ax-next-serial"
__all__ = ["POLICY", "AsyncAgent"]


def __getattr__(name):
    if name == "AsyncAgent":
        from .agent import AsyncAgent

        return AsyncAgent
    raise AttributeError(name)
