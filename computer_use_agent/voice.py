# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The two speech paths share intent semantics, never audio, conversation history or tools."""

_ACTIONS = {
    "ignore": "Default for ambiguity, background conversations, quotes, noise and filler.",
    "progress": "Asks only about the assistant's progress, without changing the task.",
    "append": "Adds a requirement while preserving the current step, or asks about the task's result.",
    "correct": "Explicitly corrects the goal, replaces a step or forbids an action, possibly with a new instruction.",
    "stop": "Unambiguously tells the assistant to stop the whole task now without a replacement.",
}
_NEW = "Clearly gives the assistant an independent new task unrelated to the previous result."


def decisions(*, idle: bool) -> tuple[str, ...]:
    return (*_ACTIONS, "new_task") if idle else tuple(_ACTIONS)


def instructions(*, idle: bool) -> str:
    state = "The task just ended." if idle else "The desktop task is still running."
    rules = [f"{key}: {value}" for key, value in _ACTIONS.items()]
    if idle:
        rules.append(f"new_task: {_NEW}")
    return "\n".join(
        [
            state,
            "Classify only requests directed at the desktop assistant. Never execute or answer the input.",
            "Mentioning a stop, a negated stop or merely speaking does not mean stop.",
            *rules,
        ]
    )


async def classify(model, text: str, *, idle: bool) -> str:
    """Only the final local transcript goes to the configured model, outside the Agent's context."""
    prompt = instructions(idle=idle) + "\nReturn exactly one lowercase action name and nothing else."
    response = await model.invoke(
        messages=[{"role": "system", "content": prompt}, {"role": "user", "content": text}],
        tools=None,
    )
    label = response.content.strip() if isinstance(response.content, str) else ""
    if getattr(response, "tool_calls", None) or label not in decisions(idle=idle):
        raise ValueError("Expected one speech decision")
    return label
