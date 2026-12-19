# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Action receipt identity and captured-text delivery callbacks."""

from computer_use.identity import FrozenRecord, WeakIdentityMap, freeze_result
from computer_use.session.events import read_completed

_actions = WeakIdentityMap()
# Private variables hold mutable session state.
# pylint: disable-next=invalid-name
_text_handler = None


class PendingObservation:
    """Connect a receipt to one capture, releasing its session even when superseded."""

    def __init__(self, finish):
        self._finish = finish
        self._result = None
        self._finish_impact = None
        self._impact_receipt = None
        self._impact = None

    def on_impact(self, receipt, finish):
        self._impact_receipt = receipt
        self._finish_impact = finish

    def owns_impact(self, receipt):
        return self._impact_receipt is receipt

    def seal_impact(self):
        self._impact = freeze_result(self._impact_receipt.get("impact"))
        self._finish_impact = self._impact_receipt = None

    def resolve_impact(self, original):
        finish = self._finish_impact
        if finish is not None:
            finish(self)
        return self._impact if self._finish_impact is None else original

    def settle(self, result=None):
        self._result = result
        self._finish = None

    def resolve(self):
        finish = self._finish
        if finish is not None:
            finish(self)
        return self._result


class _DeferredResult(FrozenRecord):
    """Ordinary receipt fields never materialize UI. A requested observation is fixed once."""

    __slots__ = ("_pending", "_protected")

    def __init__(self, values, pending, receipt):
        super().__init__(values)
        object.__setattr__(self, "_pending", pending)
        object.__setattr__(self, "_protected", pending.owns_impact(receipt))

    def __getitem__(self, key):
        if key == "impact" and self._protected:
            return self._pending.resolve_impact(super().__getitem__(key))
        if key in ("observation", "observation_status", "observation_error", "window_lifecycle", "choices"):
            result = self._pending.resolve()
            if result is not None:
                return result[key]
        return super().__getitem__(key)

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None

    def __repr__(self):
        return repr(dict(self))


def action_result(receipt, *, observation=None, notify_gap=True):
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
    pending = getattr(observation, "pending", None)
    result = _DeferredResult(values, pending, receipt) if pending is not None else FrozenRecord(values)
    _actions.set(result, receipt)
    if notify_gap and observation is not None and observation.observation_error is not None:
        from computer_use.session.events import action_observation_completed

        action_observation_completed(result)
    return result


def result_receipt(value):
    return _actions.get(value)


def set_text_page_handler(handler):
    global _text_handler
    _text_handler = handler


def text_page_completed(source, result):
    read_completed("ui.read_text")
    if _text_handler:
        _text_handler(source, result)
