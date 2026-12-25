"""DeepSeek tool definitions and public streamed message assembly."""

from contextvars import ContextVar

from .common import pack


def message(role, content):
    return {
        "role": role,
        "content": content if isinstance(content, str) else pack(content),
    }


def function(name, description, *, assignment=False):
    fields = {}
    if assignment:
        fields["instruction"] = {
            "type": "string",
            "description": "Stage goal and necessary context.",
        }
        fields["product"] = {
            "type": "string",
            "description": "Only the exact text for the Executor to paste verbatim. Omit for all other purposes. Never include working notes.",
        }
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": fields,
                "required": ["instruction"] if assignment else [],
                "additionalProperties": False,
            },
        },
    }


TOOLS = [
    function(
        "delegate",
        "Give the idle Executor a coherent assignment. It runs asynchronously.",
        assignment=True,
    ),
    function(
        "update_assignment",
        "Change the active assignment without restarting the Executor.",
        assignment=True,
    ),
    function(
        "get_progress",
        "Keep the active assignment unchanged. Receive accumulated computer events and operator status.",
    ),
]


def merge(parts):
    content, tools = [], {}
    for _, part in parts:
        if text := part.get("content"):
            content.append(text)
        for fragment in part.get("tool_calls", []):
            i = fragment["index"]
            c = tools.setdefault(
                i,
                {
                    "id": "",
                    "type": "function",
                    "function": {"name": "", "arguments": ""},
                },
            )
            if fragment.get("id"):
                c["id"] = fragment["id"]
            for key in c["function"]:
                c["function"][key] += (fragment.get("function") or {}).get(key) or ""
    m = message("assistant", "".join(content))
    if tools:
        m["tool_calls"] = list(tools.values())
    return m


class Native:
    """Per-conversation provider state. Private reasoning stays in memory."""

    def __init__(self, trace):
        self.trace = trace
        self.memory = {}
        self.thoughts = ContextVar("high_reasoning")

    def thought(self, s):
        self.thoughts.get().append(s)

    def delta(self, call, d, at):
        public = {k: d[k] for k in ("content", "tool_calls") if d.get(k)}
        if public:
            call["native_deltas"].append([at, public])
            call.setdefault("first_text", at)
            call["text_chunks"] += 1
            call["last_delta"] = at
