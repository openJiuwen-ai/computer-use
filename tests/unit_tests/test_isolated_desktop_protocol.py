# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import pytest
from computer_use.protocol.execution import input_impact
from computer_use.protocol.session import NATIVE_PROTOCOL_VERSION, decode_hello


def hello(*, isolated):
    result = {
        "platform": "macos",
        "globalInputAllowed": False,
        "maxTimeoutMs": 30000,
        "capabilities": ["cancel", "requestDedup", "nativeOperations"],
    }
    if isolated:
        result["capabilities"].append("nativeIsolatedDesktopV1")
        result["isolatedDesktop"] = {"uid": 502, "securitySession": 123456}
    return {"version": NATIVE_PROTOCOL_VERSION, "session": "driver-instance", "id": 0, "result": result}


def test_isolated_handshake_reports_gui_identity_without_changing_shared_hello():
    assert "isolatedDesktop" not in decode_hello(hello(isolated=False), False)
    assert decode_hello(hello(isolated=True), False)["isolatedDesktop"] == {"uid": 502, "securitySession": 123456}


@pytest.mark.parametrize(
    "change", ["missingIdentity", "missingCapability", "wrongPlatform", "invalidUid", "invalidSession"]
)
def test_isolated_handshake_rejects_inconsistent_identity(change):
    reply = hello(isolated=True)
    result = reply["result"]
    if change == "missingIdentity":
        del result["isolatedDesktop"]
    elif change == "missingCapability":
        result["capabilities"].remove("nativeIsolatedDesktopV1")
    elif change == "wrongPlatform":
        result["platform"] = "windows"
    elif change == "invalidUid":
        result["isolatedDesktop"]["uid"] = True
    else:
        result["isolatedDesktop"]["securitySession"] = -1
    with pytest.raises(ValueError):
        decode_hello(reply, False)


def test_effect_retains_session_event_transport():
    effect = {
        "stage": "input",
        "device": "keyboard",
        "transport": "sessionEvent",
        "mechanism": "CGEvent.post.cgSessionEventTap",
        "state": "invoked",
    }
    wire = {"coverage": "complete", "effects": [effect], "foregroundChanged": "no", "clipboardRestoration": "notUsed"}
    assert input_impact.parse(wire)["effects"] == [effect]
