# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the full message contract with a single independently declared mechanism."""

from dataclasses import replace

import pytest
from computer_use.interaction.write.engine import Engine
from computer_use.native.contracts import GlobalTarget, HostPolicy, Intent
from computer_use.native.transport import ConnectionPort, encode_target

from regression.background.test_background_read_transport import ReplyConnection
from regression.test_main_read_transport_compat import input_context
from regression.test_windows_virtual_input import APP, ELEMENT

POINT = replace(APP, capture="original-frame")


@pytest.fixture
def anyio_backend():
    return "asyncio"


class SingleMechanism(ReplyConnection):
    """A driver which still speaks the bound wire, without optional feature names."""

    def __init__(self, target, unit, channel):
        super().__init__(None, platform="windows")
        self._hello["capabilities"] += (
            "nativeBoundContracts", "nativeWindowScope", "nativeTextInput", "nativeActionIntents",
            "nativeKeyboardIntents", "nativePointer", "nativeFocusIntentV1",
        )
        self.target = encode_target(target)
        self.unit = unit
        self.channel = channel
        self.click = False

    def _write(self, value):
        method = value["method"]
        if method == "begin":
            result = {"operation": "original", "target": self.target, "remainingMs": 1500}
            self.click = "clickContract" in value["params"]
            if self.click:
                result["clickContract"] = value["params"]["clickContract"]
        elif method == "inspect":
            result = input_context(self.target, 1)
            unit = {
                "id": "one",
                "unit": self.unit,
                "channel": self.channel,
                "supported": "unknown",
                "readiness": "yes",
                "pending": [],
                "backgroundPreparation": "no",
                "globalInput": "no",
            }
            if self.unit == "native_action":
                unit["action"] = {"name": "Invoke.Invoke"}
            if self.click:
                action = self.unit == "native_action"
                unit["click"] = {
                    "routeFamily": "windows.invoke" if action else "windows.directed",
                    "interaction": "semantic" if action else "pointer",
                    "delivery": "object_action" if action else "surface_pointer",
                    "admission": "ready", "reason": None, "preparationOptions": [], "preferenceProfile": "default",
                }
                if action:
                    unit["click"]["equivalence"] = "capturedPointClick" if self.target["capture"] else "elementClick"
            result.update(primitives=[unit], enabled="unknown", nativeRole=None, actionsComplete=False)
        elif method == "execute":
            result = {
                "target": self.target,
                "dispatch": "dispatched",
                "detail": "entered once",
                "preparation": [],
                "confirmation": "unavailable",
                "cleanup": "complete",
                "errorCode": None,
                "retryReason": None,
                "context": None,
            }
            if self.click:
                action = self.unit == "native_action"
                result["click"] = {
                    "preparationEvidence": [],
                    "continuation": {"kind": "stop", "target": self.target,
                                      "routeFamily": "windows.invoke" if action else "windows.directed"},
                    "transportEvidence": {"kind": "nativeAction" if action else "posted", "callEntered": True,
                                           "callReturned": True, "submitted": None if action else 2,
                                           "expected": None if action else 2},
                }
        else:
            assert method == "finish"
            result = {"cleanup": "complete"}
        self.payload = {"result": result}
        super()._write(value)


@pytest.mark.anyio
@pytest.mark.parametrize("platform", ["macos", "linux", "windows"])
@pytest.mark.parametrize(("target", "kind", "unit", "channel", "options"), [
    (APP, "key", "key_sequence", "keyboard", {"key": "ctrl+n"}),
    (ELEMENT, "replace", "key_sequence", "keyboard", {"text": "a"}),
    (ELEMENT, "scroll", "native_scroll", "object", {"pages": 1, "direction": "up"}),
    (ELEMENT, "click", "pointer_sequence", "pointer", {"button": "right", "count": 1}),
])
async def test_bound_primitive_does_not_require_a_second_discovery_flag(platform, target, kind, unit, channel, options):
    connection = SingleMechanism(target, unit, channel)
    connection._hello.update(
        platform=platform,
        capabilities=("nativeOperations", "nativeUnitReadinessV2", "nativeBoundContracts"),
    )
    result = await Engine(ConnectionPort(connection, HostPolicy())).execute(Intent(kind, options), target)
    assert [msg["method"] for msg in connection.sent] == ["begin", "inspect", "execute", "finish"]
    assert result["status"] == "dispatched"


@pytest.mark.anyio
@pytest.mark.parametrize("advertise", ["bound", "legacy", "both"])
@pytest.mark.parametrize(("target", "kind", "unit", "channel", "options"), [
    (ELEMENT, "key", "key_sequence", "keyboard", {"key": "ctrl+n"}),
    (ELEMENT, "insert", "key_sequence", "keyboard", {"text": "a"}),
    (ELEMENT, "insert", "native_text_edit", "editor", {"text": "a"}),
    (ELEMENT, "replace", "native_text_edit", "editor", {"text": "a"}),
    (ELEMENT, "replace", "native_value_replace", "object", {"text": "a"}),
    (ELEMENT, "replace", "key_sequence", "keyboard", {"text": "a"}),
    (ELEMENT, "action", "native_action", "object", {"action": "Invoke.Invoke"}),
    (ELEMENT, "scroll", "native_scroll", "object", {"pages": 1, "direction": "up"}),
    (ELEMENT, "scroll", "pointer_sequence", "pointer", {"pages": 1, "direction": "up"}),
    (ELEMENT, "paste", "clipboard_paste", "keyboard", {"text": "a"}),
    (APP, "key", "key_sequence", "keyboard", {"key": "ctrl+n"}),
    (APP, "insert", "key_sequence", "keyboard", {"text": "a"}),
    (APP, "insert", "native_text_edit", "editor", {"text": "a"}),
    (APP, "paste", "clipboard_paste", "keyboard", {"text": "a"}),
    (POINT, "scroll", "native_scroll", "object", {"pages": 1, "direction": "left", "x": 10, "y": 9}),
    (POINT, "scroll", "pointer_sequence", "pointer", {"pages": 1, "direction": "left", "x": 10, "y": 9}),
    (POINT, "drag", "pointer_sequence", "pointer", {"fromX": 1, "fromY": 2, "toX": 10, "toY": 9}),
    (POINT, "click", "native_action", "object", {"button": "left", "count": 1, "x": 10, "y": 9}),
    (POINT, "click", "pointer_sequence", "pointer", {"button": "left", "count": 1, "x": 10, "y": 9,
                                                     "pointerOnly": True}),
    (ELEMENT, "click", "native_action", "object", {"button": "left", "count": 1}),
    (ELEMENT, "click", "pointer_sequence", "pointer", {"button": "right", "count": 1}),
    (ELEMENT, "click", "pointer_sequence", "pointer", {"button": "left", "count": 2}),
])
async def test_single_declared_unit_reaches_windows_once(target, kind, unit, channel, options, advertise):
    connection = SingleMechanism(target, unit, channel)
    if kind == "click":
        connection._hello["capabilities"] += ("nativeClickPipelineV3",)
    if advertise == "bound":
        discovery = {
            "nativeWindowScope", "nativeActionIntents", "nativeKeyboardIntents", "nativeFocusIntentV1",
            "nativeTextInput", "nativePointer",
        }
        connection._hello["capabilities"] = tuple(flag for flag in connection.capabilities if flag not in discovery)
    if advertise == "both":
        connection._hello["capabilities"] += ("nativeTextReplacement", "nativeElementPointer", "nativeScrollPattern")
    result = await Engine(ConnectionPort(connection, HostPolicy())).execute(Intent(kind, options), target)
    assert [msg["method"] for msg in connection.sent] == ["begin", "inspect", "execute", "finish"]
    sent = [msg["params"]["command"] for msg in connection.sent if msg["method"] == "execute"]
    assert sent == [{"target": encode_target(target), "primitiveId": "one", "kind": unit, "foreground": False}]
    assert result["impact"]["attempts"][0]["dispatch"] == "dispatched"


@pytest.mark.anyio
@pytest.mark.parametrize("target", [ELEMENT, APP, GlobalTarget("session")])
@pytest.mark.parametrize("kind", ["key", "paste", "insert"])
async def test_legacy_command_logging_never_exports_requested_text_or_chords(target, kind, monkeypatch):
    actual = []
    monkeypatch.setattr("computer_use.native.connection.diagnostic", lambda record, **kwargs: actual.append(record))
    payload = {"key": "ctrl+shift+F11"} if kind == "key" else {"text": "private文字-16"}
    connection = SingleMechanism(target, "key_sequence", "keyboard")
    connection._hello["capabilities"] += ("nativeGlobalInput",)
    intent = Intent(kind, payload, global_input=isinstance(target, GlobalTarget))
    await ConnectionPort(connection, HostPolicy()).begin(intent, target, 1000)
    assert connection.sent[0]["params"]["intent"]["parameters"] == payload
    record = next(item for item in actual if item["kind"] == "command_start")
    assert record["params"]["intent"]["kind"] == kind
    assert next(iter(payload.values())) not in repr(actual)
