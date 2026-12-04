# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A protocol-6 peer exercising global input without touching the desktop."""

import json
import sys
from pathlib import Path


def run(journal, configuration, packet_audit="[]"):
    platform, dispatch, cleanup, confirmation, global_input, extra_capabilities, held_drag = json.loads(configuration)
    capabilities = ["cancel", "requestDedup", "nativeOperations", *extra_capabilities]
    if global_input:
        capabilities.extend(("nativeGlobalInput", "nativePointLocation"))
    if held_drag:
        kinds = ("drag_begin", "drag_move", "drag_end") if held_drag is True else held_drag
        capabilities.append("nativeGlobalInputIntentsV1")
        capabilities.extend(f"nativeGlobalInput:{kind}" for kind in kinds)
    for line in sys.stdin:
        request = json.loads(line)
        method, params = request["method"], request["params"]
        if method != "hello":
            with open(journal, "a", encoding="utf-8") as stream:
                stream.write(json.dumps([method, params]) + "\n")
        if method == "hello":
            result = {
                "platform": platform,
                "globalInputAllowed": params["globalInputAllowed"],
                "maxTimeoutMs": 30000,
                "capabilities": capabilities,
            }
        elif method == "begin":
            result = {"operation": "operation", "target": params["target"], "remainingMs": 30000}
        elif method == "execute":
            for event in json.loads(packet_audit):
                sys.stderr.write(json.dumps({"requestId": request["id"], "message": event}) + "\n")
                sys.stderr.flush()
            result = {
                "target": params["command"]["target"],
                "dispatch": dispatch,
                "detail": "Input delivered",
                "preparation": [],
                "confirmation": confirmation,
                "cleanup": "complete",
                "context": None,
                "errorCode": None if dispatch == "dispatched" or confirmation == "confirmed" else "execution_unknown",
                "retryReason": None,
            }
        elif method == "finish":
            result = {"cleanup": cleanup}
        elif method == "locatePoint":
            point = params["point"]
            result = {"point": {"x": -90, "y": 24} if point is None else {"x": point["x"] - 300, "y": point["y"] + 40}}
        else:
            raise AssertionError(f"Raw input unexpectedly requested {method}")
        envelope = {"version": 6, "session": "session", "id": request["id"], "result": result}
        sys.stdout.write(json.dumps(envelope) + "\n")
        sys.stdout.flush()


def run_isolated(journal, proof, fault_file=None):
    """Serve a real tree and require every write to enter the foreground channel."""
    from sdk_migration_replay_driver import CAPABILITIES, SESSION, SURFACE, reply, scalar

    capabilities = [*CAPABILITIES, "nativeGlobalInput", "nativeWindowScope", "nativeWindowCatalogue"]
    if proof is not None:
        capabilities.append("nativeIsolatedDesktopV1")
    device = None
    selector = "instance:fixture"
    surface = {**SURFACE, "instance": selector}
    catalogue_surface = {**surface, "node": None, "parentState": "unknown", "modal": None, "accessibility": False}
    revoked = False
    with open(journal, "a", encoding="utf-8", buffering=1) as stream:
        for line in sys.stdin:
            request = json.loads(line)
            method, params = request["method"], request["params"]
            stream.write(json.dumps([method, params]) + "\n")
            envelope = {"version": 6, "session": SESSION, "id": request["id"]}
            fault = fault_file.read_text() if fault_file and fault_file.exists() else None
            if method == "begin" and (revoked or fault in ("unavailable", "revoke")):
                revoked = revoked or fault == "revoke"
                envelope["error"] = {
                    "code": "desktop_unavailable", "target": "request", "effect": "none",
                    "detail": "desktop unavailable", "next": "check the desktop",
                }
            elif method == "hello":
                result = {
                    "platform": "macos",
                    "globalInputAllowed": params["globalInputAllowed"],
                    "maxTimeoutMs": 120000,
                    "capabilities": capabilities,
                }
                if proof is not None:
                    result["isolatedDesktop"] = proof
            elif method == "inspect" and params["query"]["kind"] == "windowCatalogue":
                result = {
                    "kind": "windowCatalogue",
                    "appName": params["query"]["appName"],
                    "platform": "macos",
                    "session": SESSION,
                    "stopReasons": [],
                    "observed": {"id": "catalogue", "startedAt": 1, "completedAt": 2},
                    "windows": [{"selector": selector, "window": catalogue_surface, "appIsForeground": True}],
                }
            else:
                result = reply(request, writes=0)
                if method == "inspect" and params["query"]["kind"] == "applications":
                    result["applications"] = [{**result["applications"][0], "id": selector}]
                if method == "inspect" and params["query"]["kind"] == "surfaces":
                    result.update(application=selector, surfaces=[surface])
                if method == "begin" and params["mode"] == "write":
                    device = "mouse" if params["intent"]["kind"] == "click" else "keyboard"
                if method == "inspect" and params["query"]["kind"] == "nodes":
                    for node in result["nodes"]:
                        if node["id"] == "button-node":
                            for prop in node["properties"]:
                                if prop["key"] == ["macos.ax", "AXTitle"]:
                                    prop["value"] = scalar("Fixture field")
                                if prop["key"] == ["macos.ax", "AXRole"]:
                                    prop["value"] = scalar("AXTextField")
                if method == "execute":
                    assert params["command"]["kind"] == "global_input"
                    if fault == "partial":
                        revoked = True
                        result.update(dispatch="partial", errorCode="desktop_unavailable", detail="interrupted gesture")
                    result["impact"] = {
                        "coverage": "complete",
                        "foregroundChanged": "no",
                        "clipboardRestoration": "notUsed",
                        "effects": [
                            {
                                "stage": "input",
                                "device": device,
                                "transport": "sessionEvent",
                                "mechanism": "session fixture",
                                "state": "invoked",
                            }
                        ],
                    }
            if revoked:
                envelope["isolatedDesktopRevoked"] = True
            if "error" not in envelope:
                envelope["result"] = result
            sys.stdout.write(json.dumps(envelope) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    if sys.argv[2] == "--isolated":
        run_isolated(sys.argv[1], json.loads(sys.argv[3]), Path(sys.argv[4]) if len(sys.argv) > 4 else None)
    else:
        run(*sys.argv[1:])
