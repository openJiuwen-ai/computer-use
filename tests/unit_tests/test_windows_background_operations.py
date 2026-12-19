# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from dataclasses import replace

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.routes.policy import Attempts, choose
from computer_use.native.contracts import Channel, HostPolicy, Intent, Knowledge, Primitive
from regression.compatibility.click_route_fixtures import facts


@pytest.mark.parametrize(
    ("kind", "unit", "channel"),
    [
        ("scroll", "pointer_sequence", Channel.POINTER),
        ("drag", "pointer_sequence", Channel.POINTER),
        ("paste", "clipboard_paste", Channel.KEYBOARD),
        ("focus", "prepare_receiver", Channel.KEYBOARD),
    ],
)
def test_windows_object_calls_exclude_global_input_and_activation_with_default_permissions(kind, unit, channel):
    local = Primitive("local", unit, channel, Knowledge.YES, Knowledge.YES, global_input=Knowledge.NO)
    desktop = replace(local, id="desktop", global_input=Knowledge.YES)
    activate = replace(
        local, id="activation", readiness=Knowledge.NO, pending=("foreground",), preparation_options=("foreground",)
    )
    request = Intent(kind, {"text": "test"} if kind == "paste" else {})

    def select(*offers):
        return choose(facts(*offers, platform="windows"), request, HostPolicy(), Attempts())

    for unsafe in (desktop, activate):
        with pytest.raises(ComputerUseError) as error:
            select(unsafe)
        assert (error.value.code, error.value.effect) == ("input_unavailable", "none")
        if kind != "focus":
            assert select(unsafe, local).primitive == local


def test_clipboard_edit_evidence_is_specific_to_directed_paste():
    from computer_use.interaction.write.routes.policy import has_exact_keyboard_edit_route
    from computer_use.protocol.execution import _validate_primitive

    unit = Primitive(
        "paste",
        "clipboard_paste",
        Channel.KEYBOARD,
        Knowledge.YES,
        Knowledge.YES,
        global_input=Knowledge.NO,
        keyboard_editing="paste",
    )
    assert has_exact_keyboard_edit_route(facts(unit, platform="windows"), Intent("paste", {"text": "a"}), Attempts())
    wire = {
        "id": "paste",
        "unit": "clipboard_paste",
        "channel": "keyboard",
        "supported": "yes",
        "readiness": "yes",
        "globalInput": "no",
        "keyboardEditing": "paste",
        "pending": [],
    }
    _validate_primitive(wire)
    for wrong in ({"globalInput": "yes"}, {"unit": "key_sequence"}, {"keyboardEditing": "replace"}):
        with pytest.raises(ValueError):
            _validate_primitive(wire | wrong)
    with pytest.raises(ValueError):
        replace(unit, global_input=Knowledge.YES)


@pytest.mark.parametrize(("kind", "retain"), [("read", False), ("key", True), ("scroll", True), ("global", False)])
def test_postwrite_desktop_evidence_uses_the_original_windows_operation(kind, retain):
    import asyncio
    from types import SimpleNamespace

    from computer_use.native.contracts import Binding, GlobalTarget
    from computer_use.native.foreground_return import foreground_return_scope
    from computer_use.native.transport import ConnectionPort

    async def request(method, params, _options):
        if method == "begin":
            return {"operation": "op", "target": params["target"]}
        assert method == "finish"
        assert params.get("afterObservation", False) is retain
        return {"cleanup": "complete", **({"foregroundPending": True} if retain else {})}

    async def run():
        port = ConnectionPort(
            SimpleNamespace(
                protocol_version=6,
                platform="windows",
                session_identity=(1, "s"),
                request=request,
                capabilities={"nativePostwriteForegroundReturn"},
            ),
            HostPolicy(),
        )
        target = Binding("s", "app", "window", "surface")
        with foreground_return_scope(port) as owner:
            if kind == "read":
                await port.begin_read(target, 800)
            elif kind == "global":
                await port.begin(Intent("key", {"key": "F8"}, global_input=True), GlobalTarget("s"), 800)
            else:
                await port.begin(Intent(kind, {}), target, 800)
            await port.finish("op")
            assert owner.operation == ("op" if retain else None)

    asyncio.run(run())


def test_postwrite_desktop_evidence_cannot_erase_a_transient_change():
    from computer_use.interaction.write.impact import actual_impact
    from computer_use.interaction.write.request.foreground_return import merge_return
    from computer_use.native.contracts import Cleanup
    from computer_use.native.foreground_return import ForegroundReturnReceipt
    from computer_use.native.transport import decode_native_impact

    def impact(change):
        return decode_native_impact(
            {
                "coverage": "complete",
                "effects": [],
                "foregroundChanged": change,
                "clipboardRestoration": "notUsed",
                "desktopChanges": {
                    "keyboardFocus": change,
                    "cursor": "no",
                    "targetOrder": "unknown",
                    "clipboard": "no",
                    "inputActivity": "yes",
                    "globalInput": "no",
                },
            }
        )

    before = {"dispatch": "dispatched", "cleanup": "unknown", "actual": actual_impact(impact("yes"))}
    delta = ForegroundReturnReceipt(impact("no"), (), Cleanup("complete"))
    merged = merge_return({"attempts": (before,)}, delta, separate_cleanup=True)["attempts"][0]
    assert merged["dispatch"] == "dispatched"
    assert merged["cleanup"] == "unknown"
    assert merged["actual"]["foreground_changed"] == "yes"
    assert merged["actual"]["desktop_changes"]["keyboard_focus"] == "yes"
    assert merged["actual"]["desktop_changes"]["global_input"] == "no"
    assert merged["actual"]["desktop_changes"]["cursor"] == "no"


@pytest.mark.anyio
async def test_lost_postwrite_session_preserves_input_cleanup_in_error_and_public_receipt(monkeypatch):
    from types import SimpleNamespace

    from computer_use.interaction.write.request import foreground_return
    from computer_use.native.foreground_return import ForegroundReturn

    port = SimpleNamespace(calls=SimpleNamespace(retired=True), connection=SimpleNamespace(session_identity=(1, "s")))
    attempt = {"dispatch": "dispatched", "cleanup": "complete", "route": "native_action"}
    receipt = {"status": "dispatched", "target": "Edit", "detail": "opened", "impact": {"attempts": (attempt,)}}
    owner = ForegroundReturn(port, "op", (1, "s"), receipt, separate_cleanup=True)
    delivered = []
    monkeypatch.setattr(foreground_return, "action_completed", delivered.append)

    with pytest.raises(ComputerUseError) as caught:
        await foreground_return.complete_return(owner, None, None)
    error = caught.value
    assert error.scope_cleanup == "unknown" and error.action_receipt["status"] == "dispatched"
    (published,) = delivered
    assert published["scope_cleanup"] == "unknown"
    for impact in (error.impact, error.action_receipt["impact"], published["impact"]):
        (item,) = impact["attempts"]
        assert (item["dispatch"], item["cleanup"]) == ("dispatched", "complete")
        assert item["actual"]["foreground_restoration"] == "unknown"


def test_screenshot_scroll_accepts_an_addressed_viewport_but_never_a_desktop_element():
    from computer_use.native.contracts import Binding

    scroll = Intent("scroll", {"x": 42, "y": 50, "pages": 0.5, "direction": "down"})
    viewport = Primitive(
        "viewport", "native_scroll", Channel.OBJECT, Knowledge.YES, Knowledge.YES, global_input=Knowledge.NO
    )
    image = Binding("s", "a", "w", "surface", capture="image")
    target = facts(viewport, platform="windows", binding=image, independent_routes=True)
    assert choose(target, scroll, HostPolicy(), Attempts()).primitive == viewport
    for other in (
        replace(target, binding=Binding("s", None, None, None, capture="desktop")),
        replace(target, primitives=(replace(viewport, global_input=Knowledge.UNKNOWN),)),
        replace(target, platform="macos", independent_routes=False),
    ):
        with pytest.raises(ComputerUseError):
            choose(other, scroll, HostPolicy(), Attempts())
