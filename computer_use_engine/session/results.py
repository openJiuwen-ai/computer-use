# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Action receipt identity and captured-text delivery callbacks."""

from computer_use.identity import FrozenRecord, WeakIdentityMap, freeze_result
from computer_use.session.operations import computer_name, current_operation_controller

_actions = WeakIdentityMap()
_desktops = WeakIdentityMap()
# Private variables hold mutable session state.
# pylint: disable-next=invalid-name
_text_handler = None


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
    controller = current_operation_controller.get()
    if controller is not None:
        remember_desktop(result, computer_name(controller))
    if observation is not None and observation.observation_error is not None:
        from computer_use.session.events import action_observation_completed

        action_observation_completed(result)
    return result


def result_receipt(value):
    return _actions.get(value)


def remember_desktop(value, desktop):
    """Keep a public result's origin without retaining the desktop or the result."""
    _desktops.set(value, desktop)


def result_desktop(value):
    return _desktops.get(value)


def set_text_page_handler(handler):
    global _text_handler
    _text_handler = handler


def text_page_completed(source, result):
    if _text_handler:
        _text_handler(source, result)
