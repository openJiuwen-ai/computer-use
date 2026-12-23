# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.client.targets import Target
from computer_use.errors import ComputerUseError
from computer_use.interaction.global_input import GlobalInput
from computer_use.interaction.requests import ComputerInput
from computer_use.interaction.write.routes.policy import Attempts, choose
from computer_use.native.contracts import Binding, HostPolicy, Intent
from computer_use.native.transport import ConnectionPort, encode_target
from computer_use.session.interface_images import ImagePiece, InterfaceImage
from computer_use.session.results import action_result
from regression.compatibility.click_route_fixtures import CLICK, TARGET, click_route, facts
from regression.compatibility.global_input_fixtures import PrimitiveConnection
from regression.test_image_gesture_scope import capture


@pytest.fixture
def windows(tmp_path):
    peer = PrimitiveConnection(
        tmp_path / "wire.jsonl", platform="windows",
        extra_capabilities=("nativeGlobalInputIntentsV1", "nativeGlobalInput:click", "nativeGlobalWindowClickV1"),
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
    controller.run.assert_not_awaited()
    assert [method for method, _ in peer.requests] == ["begin", "execute", "finish"]
    begin = dict(peer.requests)["begin"]
    assert begin["target"] == {"session": "session", "global": True}
    assert begin["intent"]["parameters"] == {
        **intent.parameters,
        "windowPoint": {"target": encode_target(TARGET if element else window.target),
                        "point": None if element else {"x": pixel[0], "y": pixel[1]}},
    }


def test_old_windows_driver_keeps_window_bound_computer_click_out_of_object_routing(tmp_path):
    peer = PrimitiveConnection(tmp_path / "old.jsonl", platform="windows")
    controller = SimpleNamespace(port=ConnectionPort(peer, HostPolicy()), run=AsyncMock())
    target = Target(controller, object(), TARGET, _snapshot={"binding": TARGET}, _internal=True)
    with pytest.raises(ComputerUseError) as caught:
        peer.run(GlobalInput(controller).arun(ComputerInput(Intent("click", {}, True), (target,))))
    assert caught.value.code == "unsupported_operation"
    controller.run.assert_not_awaited()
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


@pytest.mark.parametrize("allow_global", [False, True])
def test_windows_object_click_uses_only_addressed_input(allow_global):
    invoke = click_route("object_action", action="Invoke.Invoke")
    invoke = replace(invoke, click=replace(invoke.click, equivalence="elementClick"))
    physical = click_route("desktop_pointer", "preparationRequired", ("foreground",))
    directed = click_route("surface_pointer")

    def choose_click(*routes, intent=CLICK):
        target = facts(*routes, platform="windows", native_role="ControlType.Button", action_intent_offers=True)
        return choose(target, intent, HostPolicy(allow_global), Attempts())

    assert choose_click(invoke, physical).primitive == invoke
    forced = Intent("click", {"button": "left", "count": 1, "pointerOnly": True})
    assert choose_click(physical, directed, invoke, intent=forced).primitive == directed
    with pytest.raises(ComputerUseError) as error:
        choose_click(physical)
    assert error.value.code == "input_unavailable"


def test_windows_legacy_click_preserves_background_preparation_and_explicit_desktop_input():
    directed = replace(click_route("surface_pointer", "preparationRequired", ("foreground",)),
                       click=None, preparation_options=("foreground",))
    window = facts(directed, platform="windows")
    with pytest.raises(ComputerUseError) as failed:
        choose(window, CLICK, HostPolicy(), Attempts())
    assert failed.value.code == "input_unavailable"

    background = replace(directed, preparation_options=("background", "foreground"))
    preparation = choose(replace(window, primitives=(background,)), CLICK, HostPolicy(), Attempts())
    assert preparation.prepare and not preparation.foreground

    desktop = Binding("session", None, None, None, capture="old-desktop")
    pointer = replace(click_route("desktop_pointer"), click=None)
    current = facts(pointer, platform="windows", binding=desktop)
    command = choose(current, Intent("click", {"x": 15, "y": 23}, global_input=True), HostPolicy(), Attempts())
    assert command.target == desktop and command.primitive == pointer
