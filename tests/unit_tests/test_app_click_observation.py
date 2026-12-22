# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An App click can omit its successful read without weakening dispatch or failure evidence."""

import hashlib
from contextlib import nullcontext
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import directory, setup, surface
from computer_use import ComputerUseError, Element
from computer_use.native.contracts import Binding, Cleanup
from computer_use.native.foreground_return import ForegroundReturnReceipt, current_return
from computer_use.session.interface_images import ImagePiece, InterfaceImage, signature
from computer_use.session.observation import CapturedTextDocument, lazy_observation
from computer_use.session.results import result_receipt
from regression.test_image_gesture_scope import capture


@pytest.fixture
def editor():
    controller, app = setup(surface("a"))
    binding = Binding("session", "owner:a", "a", "surface:a", capture="capture-a")
    frame = replace(capture("a"), target=binding)
    piece = ImagePiece("a", frame, (0, 0, 100, 80))
    app._instance.delivered_image = InterfaceImage(
        frame.image, (piece,), signature(app._instance.members), digest=hashlib.sha256(frame.image).digest()
    )
    controller.transport.retain_session = lambda _: nullcontext()
    controller.reader.directory._query = AsyncMock(return_value=directory(surface("a")))
    controller.interfaces.read = AsyncMock(return_value=lazy_observation(CapturedTextDocument("after")))
    controller.engine.execute = AsyncMock(return_value={"status": "dispatched", "target": "editor", "detail": "sent"})
    return controller, app, binding


@pytest.mark.parametrize("retained", [True, False])
def test_click_keeps_receipt_and_foreground_cleanup_and_next_click_reads(editor, monkeypatch, retained):
    controller, app, binding = editor
    finish = AsyncMock(return_value=ForegroundReturnReceipt(None, (), Cleanup.COMPLETE))
    monkeypatch.setattr(controller.port, "finish_foreground_return", finish)
    receipt = controller.engine.execute.return_value

    async def execute(intent, target, **kwargs):
        assert target == binding
        assert intent.parameters == {"button": "left", "count": 1, "pointerOnly": True, "x": 10, "y": 20}
        owner = current_return.get()
        owner.operation, owner.session = "restore", controller.transport.session_identity
        return receipt

    controller.engine.execute.side_effect = execute
    at = app.point((10, 20)) if retained else (10, 20)
    result = app.click(at=at, force_pointer=True, observe=False)
    assert result_receipt(result) is receipt
    assert result.status == "dispatched" and result.observation_status == "not_requested"
    assert result.observation is None and result.observation_error is None
    controller.engine.execute.assert_awaited_once()
    controller.interfaces.read.assert_not_awaited()
    finish.assert_awaited_once()
    controller.engine.execute.side_effect = None
    assert app.click(at=(10, 20)).observation_status == "available"
    controller.interfaces.read.assert_awaited_once()


def test_unknown_dispatch_still_reads_and_preserves_error(editor):
    controller, app, _ = editor
    error = ComputerUseError({"code": "execution_unknown", "target": "editor", "detail": "lost", "effect": "possible"})
    controller.engine.execute.side_effect = error
    with pytest.raises(ComputerUseError) as caught:
        app.click(at=(10, 20), observe=False)
    assert caught.value is error and error.observation_status == "available"
    controller.engine.execute.assert_awaited_once()
    controller.interfaces.read.assert_awaited_once()


def test_omitting_observation_preserves_image_checks(editor):
    controller, app, _ = editor
    with pytest.raises(ComputerUseError, match="observe must be a boolean"):
        app.click(at=(10, 20), observe=0)
    app._instance.delivered_image.expired = True
    with pytest.raises(ComputerUseError) as caught:
        app.click(at=(10, 20), observe=False)
    assert caught.value.code == "snapshot_expired"
    controller.engine.execute.assert_not_awaited()


def test_element_target_uses_app_option_without_changing_element_click(editor):
    controller, app, binding = editor
    snapshot = {"binding": replace(binding, node="node:a", capture=None)}
    element = Element(controller, app, snapshot, _internal=True)
    assert app.click(at=element.target, observe=False).observation_status == "not_requested"
    controller.interfaces.read.assert_not_awaited()
    assert element.click().observation_status == "available"
    controller.interfaces.read.assert_awaited_once()


def test_element_batch_can_verify_once_without_losing_failure_observations(editor):
    controller, app, binding = editor
    element = Element(controller, app, {"binding": replace(binding, node="node:a", capture=None)}, _internal=True)
    with pytest.raises(ComputerUseError, match="observe must be a boolean"):
        element.click(observe=0)
    controller.engine.execute.assert_not_awaited()
    assert element.click(observe=False).observation_status == "not_requested"
    controller.interfaces.read.assert_not_awaited()
    error = ComputerUseError({"code": "execution_unknown", "target": "editor", "detail": "lost", "effect": "possible"})
    controller.engine.execute.side_effect = error
    with pytest.raises(ComputerUseError) as caught:
        element.click(observe=False)
    assert caught.value is error and error.observation_status == "available"
    controller.interfaces.read.assert_awaited_once()
