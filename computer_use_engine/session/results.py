# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Action receipt identity and display of public SDK reads."""

import sys
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pprint import pformat

from computer_use.identity import FrozenRecord, WeakIdentityMap, freeze_result
from computer_use.session.events import read_completed
from computer_use.types import DragFeedback

_actions = WeakIdentityMap()
_text_page_labels = WeakIdentityMap()


class VisualTextPage(FrozenRecord):
    """A prefix of a captured visual label, without a continuation cursor."""


def is_text_page(value):
    return _text_page_labels.has(value) or (
        isinstance(value, FrozenRecord) and "next" in value and "total" in value and "text" in value
    )


def read_value_text(value):
    """Render catalogues, documents and paged text for a text output stream."""
    if is_text_page(value):
        text = value.text or "Empty text."
        label = _text_page_labels.get(value)
        if label is not None:
            text = f"{label}\n{text}"
        if value.next is not None:
            text += f"\nNext cursor: {value.next!r}"
        elif isinstance(value, VisualTextPage) and len(value.text) < value.total:
            hint = "Increase length to read more." if len(value.text) < 16384 else "Use the visual element's label."
            text += f"\nShowing {len(value.text)} of {value.total} characters. {hint}"
        return text
    return value if isinstance(value, str) else pformat(value, depth=6, sort_dicts=False)


def _observation_text(observation):
    from computer_use.interaction.read.delivery import repeat

    text = repeat.summary_for(observation) or observation.text
    if observation.screenshot is not None:
        text += f"\nScreenshot: PNG ({len(observation.screenshot)} bytes)"
    return text


def print_read_result(value, *, file=None):
    """Print a completed SDK read to stdout or the specified text stream."""
    from computer_use.session.observation import LazyObservation

    stream = sys.stdout if file is None else file
    if stream is None:  # GUI Python processes can run without a console.
        return
    if isinstance(value, LazyObservation):
        text = _observation_text(value)
    elif isinstance(value, DragFeedback):
        parts = []
        if value.action is not None:
            parts.append(f"Action: {read_value_text(value.action)}")
        if value.observation is not None:
            parts.append(_observation_text(value.observation))
        if value.gesture is not None:
            parts.append(f"Gesture: {read_value_text(value.gesture)}")
        parts.extend(str(error) for error in (value.observation_error, value.gesture_error) if error is not None)
        text = "\n".join(parts)
    else:
        text = read_value_text(value)
    line = text + "\n"
    try:
        stream.write(line)
    except UnicodeEncodeError:
        # Native text can contain isolated UTF-16 surrogates. Keep the returned characters intact.
        stream.write(line.encode(stream.encoding, "backslashreplace").decode(stream.encoding))


_read_result_handler = ContextVar("computer_use_read_result_handler", default=print_read_result)
# Private variables hold mutable session state.
# pylint: disable-next=invalid-name
_text_handler = None


@contextmanager
def display_read_results(handler):
    """Route public reads to a host renderer for the duration of one execution."""
    token = _read_result_handler.set(handler)
    try:
        yield
    finally:
        _read_result_handler.reset(token)


def displayed_read(method):
    """Print the result of a synchronous public read."""

    @wraps(method)
    def read(*args, **kwargs):
        result = method(*args, **kwargs)
        try:
            _read_result_handler.get()(result)
        except Exception as error:
            if isinstance(result, DragFeedback):
                error.drag_feedback = result
            raise
        return result

    return read


def action_result(receipt, *, observation=None):
    values = dict(
        status=receipt["status"], detail=receipt["detail"], target=receipt["target"], intent=receipt.get("intent")
    )
    values["impact"] = freeze_result(receipt.get("impact"))
    if observation is not None:
        values.update(
            observation=observation.observation,
            observation_status=observation.observation_status,
            observation_error=observation.observation_error,
            window_lifecycle=observation.window_lifecycle,
            choices=observation.choices,
        )
    result = FrozenRecord(values)
    _actions.set(result, receipt)
    if observation is not None and observation.observation_error is not None:
        from computer_use.session.events import action_observation_completed

        action_observation_completed(result)
    return result


def result_receipt(value):
    return _actions.get(value)


def set_text_page_handler(handler):
    global _text_handler
    _text_handler = handler


def text_page_completed(source, result):
    ref = source.get("ref")
    _text_page_labels.set(result, "Captured text." if ref is None else f"Captured text from element {ref}.")
    read_completed("ui.read_text")
    if _text_handler:
        _text_handler(source, result)
