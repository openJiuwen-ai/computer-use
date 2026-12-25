"""Default desktop runtime. Importing this package starts no services."""

POLICY = "ax-next-dynamic"
POLICIES = (POLICY,)
OBSERVATIONS = ("hybrid", "ax")
BRIEF = "chat-brief"
CHAT_END = "chat-end"
DEFAULT_FAST_PROTOCOL = CHAT_END
HISTORY_IMAGES = (DEFAULT_FAST_PROTOCOL, BRIEF, "chat-images")
END_HINT = "最后一条指令写完后另起一行写 END，作为文本结束符。"
END_STOP = "\nEND"
DEFAULT_FAST_TARGETING = "progress-check"  # S, independent of chat layout and effort.
FAST_EFFORTS = ("off", "low", "high", "max")
DEFAULT_FAST_EFFORT = FAST_EFFORTS[0]
FORMAT_VERSION = 8


def fast_protocol_for(observation, override=None):
    if override is not None:
        return override
    return DEFAULT_FAST_PROTOCOL if observation == "hybrid" else "lines"


def __getattr__(name):
    if name == "AsyncAgent":
        from .agent import AsyncAgent

        return AsyncAgent
    raise AttributeError(name)
