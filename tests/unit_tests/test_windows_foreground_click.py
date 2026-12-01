# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.client.targets import Target
from computer_use.interaction.agent.requests import ActOnElement, UIPointer
from computer_use.interaction.global_input import GlobalInput
from computer_use.interaction.requests import ComputerInput
from computer_use.interaction.write.routes.policy import Attempts, choose, route_key
from computer_use.native.contracts import Binding, HostPolicy, Intent
from computer_use.native.transport import ConnectionPort
from computer_use.session.interface_images import ImagePiece, InterfaceImage
from computer_use.session.results import action_result
from regression.compatibility.click_route_fixtures import CLICK, TARGET, click_route, facts
from regression.compatibility.global_input_fixtures import PrimitiveConnection
from regression.test_image_gesture_scope import capture


@pytest.fixture
def windows(tmp_path):
    peer = PrimitiveConnection(
        tmp_path / "wire.jsonl", platform="windows",
        extra_capabilities=("nativeGlobalInputIntentsV1", "nativeGlobalInput:click"),
    )
    controller = SimpleNamespace(port=ConnectionPort(peer, HostPolicy()), run=AsyncMock(), _action_result=action_result)
    return peer, controller


@pytest.mark.parametrize("element", [False, True], ids=["app-point", "element"])
def test_global_click_preserves_the_original_windows_receiver(windows, element):
    peer, controller = windows
    owner, pixel = object(), (15, 23)
    window = capture("original")
    image = InterfaceImage(window.image, (ImagePiece("original", window, (0, 0, 100, 80)),), ())
    target = (
        Target(controller, owner, TARGET, _snapshot={"binding": TARGET}, _internal=True) if element
        else Target(controller, owner, window.target, _point=pixel, _image=image, _internal=True)
    )
    intent = Intent("click", {"button": "left" if element else "right", "count": 1}, global_input=True)
    peer.run(GlobalInput(controller).arun(ComputerInput(intent, (target,))))
    controller.run.assert_awaited_once()
    scoped, = controller.run.await_args.args
    assert scoped.owner is owner and scoped.global_input and scoped.intent == "click"
    if element:
        assert isinstance(scoped, ActOnElement) and scoped.snapshot["binding"] == TARGET
        assert scoped.parameters == intent.parameters
    else:
        assert isinstance(scoped, UIPointer) and scoped.image is image and scoped.points == (pixel,)
        assert scoped.options == intent.parameters
    assert peer.requests == []


@pytest.mark.parametrize("desktop_image", [False, True], ids=["screen", "desktop-image"])
def test_windows_screen_click_stays_positional(windows, desktop_image):
    peer, controller = windows
    pixel = (15, 23)
    point = (
        Target(controller, None, Binding("session", None, None, None, capture="desktop"), _point=pixel, _internal=True)
        if desktop_image else pixel
    )
    peer.run(GlobalInput(controller).arun(ComputerInput(Intent("click", {}, True), (point,))))
    controller.run.assert_not_awaited()
    methods = [method for method, _ in peer.requests]
    assert methods == (["locatePoint"] if desktop_image else []) + ["begin", "execute", "finish"]
    begin = dict(peer.requests)["begin"]
    assert begin["target"] == {"session": "session", "global": True}
    assert begin["intent"]["parameters"] == ({"x": -285, "y": 63} if desktop_image else {"x": 15, "y": 23})


@pytest.mark.parametrize("ready", [True, False], ids=["foreground", "covered"])
def test_windows_element_click_prefers_an_eligible_mouse_and_keeps_uia_as_fallback(ready):
    invoke = click_route("object_action", action="Invoke.Invoke")
    invoke = replace(invoke, click=replace(invoke.click, equivalence="elementClick"))
    mouse = click_route(
        "desktop_pointer", "ready" if ready else "preparationRequired", () if ready else ("foreground",)
    )
    target = facts(invoke, mouse, platform="windows", native_role="ControlType.Button", action_intent_offers=True)
    attempts = Attempts()
    command = choose(target, CLICK, HostPolicy(), attempts)
    assert command.primitive == mouse and command.foreground == (not ready)
    attempts.unavailable.add(route_key(command))
    assert choose(target, CLICK, HostPolicy(), attempts).primitive == invoke
    assert choose(target, CLICK, HostPolicy(False), Attempts()).primitive == invoke
