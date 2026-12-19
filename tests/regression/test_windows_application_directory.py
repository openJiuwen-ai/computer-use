# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import ComputerUseError
from computer_use.native.query.directory import select_application
from computer_use.protocol.directory import decode_directory
from computer_use.protocol.schema import SchemaError


def directory(**updates):
    return {
        "kind": "applications",
        "session": "session",
        "platform": "windows",
        "scope": "runningWindows",
        "observed": {"id": "observation", "startedAt": 0, "completedAt": 1},
        "stopReasons": ["Unrelated supplementary discovery is unavailable"],
        "nativeProcessNames": [{"application": "application:fixture", "name": "WindowsTerminal"}],
        "applications": [
            {
                "id": "application:fixture",
                "displayName": "WindowsTerminal",
                "isRunning": True,
                "path": None,
                "identifier": None,
                "windows": [{"selector": "instance:fixture", "window": "window:fixture"}],
            },
        ],
        **updates,
    }


def test_exact_native_process_name_survives_supplementary_directory_failure():
    value = directory()
    assert select_application(value, "windowsterminal")["id"] == "application:fixture"
    assert decode_directory(value) == value


@pytest.mark.parametrize("variant", ["same", "changed", "uncertain", "expired_session"])
def test_lost_installation_ticket_only_renews_an_exact_unsent_windows_launch(monkeypatch, variant):
    from computer_use.interaction.read.app_read.model import ApplicationSelection
    from computer_use.interaction.read.app_read.pipeline import _LaunchDispatch
    from computer_use.interaction.write.pipeline import WritePipeline
    from computer_use.native.contracts import Dispatch

    entry = {"id": "installation:old", "displayName": "Editor", "path": r"C:\Test\edit.exe",
                 "identifier": "org.editor", "isRunning": False}
    renewed = {**entry, "id": "installation:new"}
    if variant == "changed":
        renewed["path"] = r"C:\Other\edit.exe"
    session = "other" if variant == "expired_session" else "session"
    catalogue = directory(launchSelector=entry["identifier"], applications=[renewed],
                          stopReasons=[], session=session)
    probes = AsyncMock(return_value=catalogue)

    @asynccontextmanager
    async def lease(_, remaining):
        yield SimpleNamespace(target=SimpleNamespace(session=session))

    port = SimpleNamespace(platform="windows", calls=SimpleNamespace(operation=lease),
                           connection=SimpleNamespace(capabilities={"nativeWindowsApplicationLookup"}))
    services = SimpleNamespace(port=port, directory=SimpleNamespace(collect=probes), pending_launches={})
    attempts = []

    async def dispatch(self, intent, target, remaining, **kwargs):
        attempts.append(target.application)
        if len(attempts) == 1:
            if variant == "uncertain":
                self.state.dispatched = Dispatch.UNKNOWN
            raise ComputerUseError({"code": "stale_target", "detail": "ticket expired", "target": "startup",
                                        "effect": "possible" if variant == "uncertain" else "none"})
        return {"dispatch": "dispatched", "application": {"id": "application:editor", "isRunning": True}}

    monkeypatch.setattr(WritePipeline, "run_in_call", dispatch)
    call = SimpleNamespace(request=SimpleNamespace(selector="Editor"), remaining=lambda: 2000,
                           receipt=SimpleNamespace(launch=None))
    selection = ApplicationSelection(call, entry, None, directory())
    run = _LaunchDispatch(services)._arun(selection, None)
    if variant == "same":
        assert asyncio.run(run).application["id"] == "application:editor"
        assert attempts == ["installation:old", "installation:new"]
        assert probes.call_args.args[1]["launchSelector"] == entry["identifier"]
    else:
        with pytest.raises(ComputerUseError):
            asyncio.run(run)
        assert attempts == ["installation:old"]
        assert bool(services.pending_launches) == (variant == "uncertain")


def test_directory_protocol_does_not_coerce_python_tuples_or_numeric_subclasses():
    class IntegerSubclass(int):
        pass

    value = directory(stopReasons=())
    value["observed"]["startedAt"] = IntegerSubclass(0)
    with pytest.raises(SchemaError) as malformed:
        decode_directory(value)
    count, reasons = malformed.value.issues
    assert count["path"] == ["observed", "startedAt"]
    assert count["received"] == "Infinity"
    assert reasons["path"] == ["stopReasons"]
    assert reasons["message"] == "Invalid input: expected array, received object"


@pytest.mark.parametrize(
    "change", ["primary_incomplete", "supplementary_only", "alias", "duplicate", "native_name_conflict", "missing",
               "no_surface"]
)
def test_windows_running_name_requires_a_live_match_and_no_known_competitor(change):
    value = directory()
    selector = "WindowsTerminal"
    if change == "primary_incomplete":
        value.pop("nativeProcessNames")
    elif change == "supplementary_only":
        value["nativeProcessNames"] = []
    elif change == "alias":
        value["applications"][0]["aliases"] = ["alternate"]
        selector = "alternate"
    elif change == "no_surface":
        value["applications"][0]["windows"] = []
    elif change in ("duplicate", "native_name_conflict"):
        value["applications"].append(
            {
                **value["applications"][0],
                "id": "application:second",
                "windows": [
                    {"selector": "instance:second", "window": "window:second"},
                ],
            }
        )
        if change == "native_name_conflict":
            value["applications"][-1]["displayName"] = "Different hosted app label"
            value["nativeProcessNames"].append({"application": "application:second", "name": "WindowsTerminal"})
    else:
        selector = "missing"
    if change in ("primary_incomplete", "supplementary_only", "alias", "no_surface"):
        assert select_application(value, selector)["id"] == "application:fixture"
        return
    with pytest.raises(ComputerUseError) as caught:
        select_application(value, selector)
    assert caught.value.code == ("ambiguous_target" if change == "duplicate" else "observation_incomplete")


def test_unretained_process_can_only_disprove_a_name_match():
    data = directory()
    data["applications"][0]["identifier"] = "app.test.launch"
    row = {"application": None, "name": "Restricted"}
    data["nativeProcessNames"].append(row)
    assert decode_directory(data) == data
    assert select_application(data, "windowsterminal")["id"] == "application:fixture"
    # The incomplete, differently named process is not a conflict with an
    # explicitly addressed running installation.
    assert select_application(data, "app.test.launch", allow_catalogue_lookup=True)["id"] == "application:fixture"
    row["name"] = "WINDOWSTERMINAL"
    assert select_application(data, "app.test.launch")["id"] == "application:fixture"
    with pytest.raises(ComputerUseError, match="partial"):
        select_application(data, "WindowsTerminal")
    with pytest.raises(ValueError):
        decode_directory({**data, "stopReasons": []})


def test_non_windows_cannot_claim_primary_windows_process_name_evidence():
    value = directory(platform="macos")
    with pytest.raises(ComputerUseError) as caught:
        select_application(value, "WindowsTerminal")
    assert caught.value.code == "observation_incomplete"
    with pytest.raises(ValueError):
        decode_directory(value)
