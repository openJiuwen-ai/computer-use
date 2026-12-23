# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A heartbeat must never leave the phone awake when the owner is gone."""

import asyncio
from uuid import uuid4

import pytest
from computer_use import ComputerUseError
from computer_use.devices import harmony_phone as harmony
from computer_use.mobile.session import phone_controller, run_on_phone
from computer_use.session.operations import application_activity_scope
from test_harmonyos import SimulatedDevice


class PoweredPhone(SimulatedDevice):
    def __init__(self):
        super().__init__()
        self.awake = "AWAKE"
        self.held = 0
        self.pulses = 0

    def reply(self, name, command):
        if name == "powerState":
            return (
                f"Current State: {self.awake}  Reason: 30\nScreenOffTime: Timeout=30000ms\n"
                f"RUNNING LOCK DUMP:\n index=10 type=SCREEN name=PowerMgrKeepOnLock uid=5528 state={self.held}\n"
            )
        if name == "refreshScreen":
            assert self.awake in ("AWAKE", "DIM") and not self.held
            assert "wakeup" not in command and "power-shell timeout" not in command
            assert "-t" in command and "-f" in command and "trap" in command
            self.pulses += 1
            return ""
        return super().reply(name, command)


@pytest.fixture(name="device")
def device_fixture(monkeypatch):
    power = PoweredPhone()
    power.install(monkeypatch)
    return power


def test_active_phone_refresh_follows_the_turn_and_never_touches_the_sleep_setting(device):
    scope = uuid4().hex
    token = application_activity_scope.set(scope)
    try:
        with harmony.connect(uuid4().hex) as phone:
            phone.list_apps()
            assert not device.pulses
            phone.read(view="tree")
            phone.read(view="tree")
            assert device.pulses == 1 and not device.writes
            port = phone_controller(phone).port
            assert scope in port.activity_scopes
            run_on_phone(phone, lambda: port.end_activity_scope("somebody else"))
            assert scope in port.activity_scopes
            run_on_phone(phone, lambda: port.end_activity_scope(scope))
            assert not port.activity_scopes
            phone.read(view="tree")
            assert device.pulses == 2
    finally:
        application_activity_scope.reset(token)
    assert not port.activity_scopes


@pytest.mark.parametrize("mode", ["existing", "sleep", "disabled", "no_service"])
def test_no_refresh_for_existing_hold_sleep_or_unavailable_power_service(mode, device):
    device.held = int(mode == "existing")
    device.awake = "SLEEP" if mode == "sleep" else "AWAKE"
    if mode == "no_service":
        device.lost = "powerState"
    with harmony.connect(uuid4().hex, keep_awake=mode != "disabled") as p:
        assert "Save" in p.read(view="tree").text
    assert not device.pulses and not device.writes
    if mode == "disabled":
        assert not device.count("powerState")


def test_explicit_refresh_stops_on_close_and_abstains_after_manual_sleep(device, monkeypatch):
    from computer_use_harmonyos import activity

    monkeypatch.setattr(activity, "refresh_interval", lambda _: 0.025)
    with harmony.connect(uuid4().hex, keep_awake=True) as p:
        p.read(view="tree")
        run_on_phone(p, lambda: asyncio.sleep(0.09))
        assert device.pulses >= 2
        device.awake = "SLEEP"
        run_on_phone(p, lambda: asyncio.sleep(0.07))
        count = device.pulses
        device.awake = "AWAKE"
        run_on_phone(p, lambda: asyncio.sleep(0.07))
        assert device.pulses == count
    assert not phone_controller(p).port.activity_scopes


def test_harmony_tap_event_only_after_confirmed_dispatch(device, monkeypatch):
    from computer_use import diagnostics

    events = []
    monkeypatch.setattr(diagnostics, "_handler", lambda event: events.append(event))
    with harmony.connect(uuid4().hex) as p:
        app = p.app("editor")
        app.element("Save").click()
        app.element("query").type_text("private test")
        p.click(at=(45, 97))
        device.fail = "click"
        with pytest.raises(ComputerUseError):
            app.element("Save").click()
    taps = [e for e in events if e["kind"] == "harmonyos_tap"]
    assert [(e["x"], e["y"], e["focus"]) for e in taps] == [(60, 50, False), (60, 50, True), (45, 97, False)]
    assert all("private test" not in str(tap) for tap in taps)


def test_per_device_feedback_keeps_the_sdk_diagnostics_and_receipt(device, monkeypatch):
    from computer_use import diagnostics

    trace, feedback = [], []

    def record(kind, data):
        feedback.append((kind, data))

    monkeypatch.setattr(diagnostics, "_handler", trace.append)
    with harmony.connect(uuid4().hex) as first, harmony.connect(uuid4().hex) as second:
        port = phone_controller(first).port
        port.observer = record
        first.app("editor").element("Save").click()
        second.click(at=(31, 47))
        assert [data["x"] for kind, data in feedback if kind == "tap"] == [60]
        assert [e["x"] for e in trace if e["kind"] == "harmonyos_tap"] == [60, 31]
        assert feedback[0][0] == "ready" and feedback[-1][0] == "observed"
        device.fail = "click"
        with pytest.raises(ComputerUseError):
            first.click(at=(4, 5))
        assert sum(kind == "tap" for kind, _ in feedback) == 1
        device.fail = None

        def unavailable(kind, data):
            raise RuntimeError("observer disconnected")

        port.observer = unavailable
        assert first.click(at=(9, 19)).status == "dispatched"
        port.observer = record
    assert feedback[-1][0] == "closed"
