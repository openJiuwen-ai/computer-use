# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pin the existing Agent calls across the macOS background-route changes."""

import asyncio
import base64
import json
from hashlib import sha256
from inspect import signature
from io import BytesIO
from itertools import count
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use import App, Computer, ComputerUseError, Element
from computer_use.interaction.agent.requests import ActOnElement, ObserveUI, UIKeyboard, UIPointer
from computer_use.interaction.requests import ComputerInput
from computer_use.native.semantics import UNKNOWN, field_value
from computer_use.protocol.captures import decode_capture
from computer_use.session.interfaces import ApplicationEntry, ApplicationReferences
from computer_use.session.windows import WindowReferences
from computer_use_mcp.server import ComputerUseServer
from mcp.types import ListToolsRequest
from PIL import Image, ImageDraw


def test_open_panel_timeline_pairs_only_overlapping_native_calls_from_the_same_activity(monkeypatch):
    manual = Path(__file__).resolve().parents[2] / "manual"
    monkeypatch.syspath_prepend(str(manual))
    interval = run_path(str(manual / "macos_open_panel_activity.py"))["first_foreground_interval"]
    desktop = [{"event": "state", "state": {"pid": 10}, "sampledAtNs": 10},
               {"event": "activation", "pid": 20}, {"event": "sample", "sampledAtNs": 12}]
    stages = [{"stage": "read", "startNs": 10, "endNs": 14}, {"stage": "click", "startNs": 15, "endNs": 45}]
    fixture = {"lastElsewhereNs": 16, "firstForegroundNs": 22}
    events = [("early", 13, "willCall"), ("early", 15, "didReturn"), ("click", 18, "willCall"),
              ("click", 23, "didReturn"), ("open", 21, "willCall"), ("late", 30, "willCall")]
    calls = [{"activityId": activity, "effectId": 1, "monotonicNs": at, "phase": phase}
             for activity, at, phase in events]
    result = interval(20, fixture, desktop, stages, calls)
    assert (result["lastObservedElsewhereNs"], result["firstObservedHostNs"]) == (16, 22)
    assert result["intersectingStages"] == ["click"]
    assert [(e["activityId"], e["willCallNs"], e["didReturnNs"]) for e in result["intersectingEffects"]] == [
        ("click", 18, 23), ("open", 21, None)]
    assert interval(20, {}, desktop, stages, calls) is None


def test_open_panel_timeline_excludes_diagnostic_work_and_skipped_native_calls(monkeypatch):
    manual = Path(__file__).resolve().parents[2] / "manual"
    monkeypatch.syspath_prepend(str(manual))
    interval = run_path(str(manual / "macos_open_panel_activity.py"))["first_foreground_interval"]
    calls = []
    for name, entered, returned, invoked in (("down", 13, 15, True), ("up", 21, 23, True),
                                             ("skipped", None, None, False)):
        calls.extend([{"activityId": name, "effectId": 1, "monotonicNs": 10, "phase": "willCall"},
                      {"activityId": name, "effectId": 1, "monotonicNs": 40, "phase": "didReturn",
                       "nativeInvoked": invoked, "nativeInvokedAtNs": entered, "nativeReturnedAtNs": returned}])
    report = interval(20, {"lastElsewhereNs": 16, "firstForegroundNs": 22}, [], [], calls)
    effects = report["intersectingEffects"]
    assert [(e["activityId"], e["nativeInvokedAtNs"], e["nativeReturnedAtNs"]) for e in effects] == [("up", 21, 23)]


@pytest.mark.parametrize(("desktop", "transition", "native", "expected"), [
    ("pass", None, [], "inputAndHostDesktopVerified"),
    ("inconclusive", None, [], "inconclusive"),
    ("pass", {"firstObservedHostNs": 10}, [], "interference"),
    ("pass", None, [{"targetWindowRaisedOverForeground": "yes"}], "interference"),
    ("interference", None, [], "interference"),
])
def test_open_panel_verified_text_preserves_separate_desktop_outcome(monkeypatch, desktop, transition, native, expected):
    manual = Path(__file__).resolve().parents[2] / "manual"
    monkeypatch.syspath_prepend(str(manual))
    verdict = run_path(str(manual / "macos_open_panel_activity.py"))["panel_verdict"]
    assert verdict({"inputVerified": True, "desktop": {"status": desktop},
                    "firstForegroundInterval": transition, "native": native}) == expected


@pytest.mark.parametrize(("fronts", "outcome"), [
    ([3, 3], "originalThroughout"), ([3, 5, 3], "returnedToOriginal"), ([3, 5], "hostAtLastSample"),
    ([3, 7, 3], "unknown"), ([], "unknown"),
])
def test_open_panel_distinguishes_temporary_foreground_from_unreturned_focus(monkeypatch, fronts, outcome):
    manual = Path(__file__).resolve().parents[2] / "manual"
    monkeypatch.syspath_prepend(str(manual))
    classify = run_path(str(manual / "macos_open_panel_activity.py"))["host_foreground_outcome"]
    rows = [{"event": "start", "pid": 3}, *({"event": "state", "state": {"pid": pid}} for pid in fronts)]
    assert classify(rows, 5) == outcome


@pytest.mark.parametrize("condition", ["unmeasuredOrder", "click", "write", "unknownInitialText", "existingMarker"])
def test_open_panel_preserves_field_outcome_and_stops_new_input_on_interference(tmp_path, monkeypatch, condition):
    manual = Path(__file__).resolve().parents[2] / "manual"
    monkeypatch.syspath_prepend(str(manual))
    run = run_path(str(manual / "macos_open_panel_activity.py"))["run"]
    monkeypatch.setitem(run.__globals__, "stamp", count(1).__next__)
    output = tmp_path / "panel"
    driver = tmp_path / "driver"
    driver.touch()
    state = {"pid": 20, "documentCGWindowID": 200, "firstForegroundNs": None, "hasSheet": True,
             "parentClicks": 0, "siblingClicks": 0}
    image = BytesIO()
    Image.new("RGB", (200, 100)).save(image, "PNG")
    report_event = SimpleNamespace()
    monitor = Mock(processes=[object()])
    monitor.finish.return_value = {"status": "inconclusive", "exact_target_coverage": False}
    client = Mock()
    app = client.app.return_value
    app.read.side_effect = [SimpleNamespace(text="Window 7: modal parent=1"),
                            SimpleNamespace(screenshot=image.getvalue())]
    receipt = SimpleNamespace(status="dispatched", detail="", impact=SimpleNamespace(attempts=[]))
    app.click.return_value = app.type_text.return_value = receipt

    def launch(*args, **kwargs):
        (output / "state.json").write_text(json.dumps(state))

    def write(label):
        if condition == label:
            state["firstForegroundNs"] = 100
            (output / "state.json").write_text(json.dumps(state))
        return receipt

    app.click.side_effect = lambda **_: write("click")
    app.type_text.side_effect = lambda *_, **__: write("write")

    def connect(_):
        report_event.handler({"kind": "connection", "executable": str(driver)})
        for phase, event in (("willCall", 1), ("didReturn", 2)):
            report_event.handler({"value": {"kind": "input_activity", "phase": phase, "eventType": event,
                                            "activityId": "sample", "effectId": event, "monotonicNs": event}})
        return app

    client.app.side_effect = connect
    field = {"kind": "field", "rect": [20, 10, 40, 10]}
    initially_written = None if condition == "unknownInitialText" else condition == "existingMarker"
    observations = [json.dumps([{"kind": "sheet", "rect": [0, 0, 200, 100]},
                                {**field, "focused": focused, "appFocusMatch": focused, "hasTestText": written}])
                    for focused, written in ((False, initially_written), (True, False), (True, True))]
    monkeypatch.setitem(run.__globals__, "subprocess", SimpleNamespace(run=launch,
                                                                      check_output=Mock(side_effect=observations)))
    monkeypatch.setitem(run.__globals__, "Computer", Mock(return_value=client))
    monkeypatch.setitem(run.__globals__, "DesktopMonitor", Mock(return_value=monitor))
    monkeypatch.setitem(run.__globals__, "native_driver", lambda: {"command": str(driver)})
    monkeypatch.setitem(run.__globals__, "build_fixture", lambda *args: output / "Owned.app")
    monkeypatch.setitem(run.__globals__, "set_diagnostic_handler",
                        lambda handler: setattr(report_event, "handler", handler))
    failure = {"unmeasuredOrder": "inconclusive", "unknownInitialText": "inconclusive", "existingMarker": "already present"}.get(condition, "host became frontmost")
    with pytest.raises(AssertionError, match=failure):
        run(output, False)
    evidence = json.loads((output / "evidence.json").read_bytes())
    if condition == "existingMarker":
        app.click.assert_not_called()
        app.type_text.assert_not_called()
        assert evidence["status"] == "incomplete" and "afterClick" not in evidence
    elif condition == "click":
        assert evidence["status"] == "interference" and evidence["afterClick"]["focused"]
        app.type_text.assert_not_called()
        assert "afterWrite" not in evidence
    else:
        assert evidence["afterClick"]["focused"] and evidence["inputVerified"] and evidence["afterWrite"]["hasTestText"]
        assert evidence["status"] == ("interference" if condition == "write" else "inconclusive")
    assert evidence["stages"][-1]["stage"] == "client close"
    monitor.finish.assert_called_once_with(target_windows=(200,))
    client.close.assert_called_once()


def test_macos_query_preserves_numeric_enable_and_selection_as_binary_states():
    node = {"fieldStatus": {}, "values": {"AXEnabled": 1, "AXSelected": 0, "AXFocused": 1}}
    assert field_value("macos", node, "enabled") is True
    assert field_value("macos", node, "selected") is False
    assert field_value("macos", node, "focused") is UNKNOWN
    node["fieldStatus"]["AXEnabled"] = {"state": "error"}
    node["values"]["AXSelected"] = 2
    assert field_value("macos", node, "enabled") is UNKNOWN
    assert field_value("macos", node, "selected") is UNKNOWN


@pytest.mark.parametrize(
    "label",
    ["16 (*) 公共交通, Minimum: 0, Maximum: 0", "16 (*) 标签 (selected) 公共交通, Minimum: 0, Maximum: 0"],
)
def test_background_gate_reads_transit_with_native_selection_detail(label):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    validate = run_path(str(harness))["confirmed_transit"]
    observation = SimpleNamespace(
        text=f"{label}\n186 文本栏 Placeholder: 起点, Value: 天安门\n189 文本栏 Placeholder: 终点, Value: 中国国家图书馆"
    )
    result = validate(observation)
    assert result is not None and result.ref == 16 and result.text.startswith("(*)")


@pytest.mark.parametrize("directions_label", ["路线", "开车42分钟", "开车1小时8分钟", "开车2小时"])
def test_maps_search_can_submit_a_complete_query_with_an_empty_results_table(directions_label):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    open_directions = run_path(str(harness))["open_directions_for_library"]
    query = SimpleNamespace(text=(
        "36 搜索文本栏 (text-input, reports focus) Placeholder: 搜索地点或地址, Value: 国家图书馆\n"
        "  108 表格 (clickable) 搜索结果, Secondary Actions: 退出\n"
        "65 button 天气"
    ))
    place = SimpleNamespace(text=(
        'Region: 114 标题 (clickable) "中国国家图书馆, 图书馆 · 北京市海淀区"\n'
        f'    115 button {directions_label}\n201 button {directions_label}'
    ))
    maps = Mock()
    maps.read.return_value = query

    def observe(label, check):
        return check(place if label == "maps-library-directions" else query)
    maps.until.side_effect = observe
    open_directions(maps, query)
    maps.key.assert_called_once_with("maps-submit-library-search", "Return")
    assert maps.click.call_args.args[1].ref == 115


@pytest.mark.parametrize(
    "replacement",
    [None, ("Value: 天安门", "Value: 西单"), ("Value: 中国国家图书馆", "Value: 北京西站"),
     ("(*) 公共交通", "( ) 公共交通")],
    ids=["current-route", "changed-start", "changed-destination", "changed-mode"],
)
def test_maps_overview_image_requires_the_requested_transit_route_in_its_tree(monkeypatch, replacement):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    find_route = run_path(str(harness))["find_route"]
    match = (
        "16 (*) 公共交通, Minimum: 0, Maximum: 0\n"
        "186 文本栏 Placeholder: 起点, Value: 天安门\n"
        "189 文本栏 Placeholder: 终点, Value: 中国国家图书馆\n"
        "29 41分钟 · ¥4"
    )
    expected = SimpleNamespace(text=match)
    frame = SimpleNamespace(text=match if replacement is None else match.replace(*replacement), screenshot=b"png")
    maps = SimpleNamespace(
        read=Mock(side_effect=[SimpleNamespace(text=""), frame]),
        until=lambda _name, validate, **_kwargs: validate(expected),
    )
    monkeypatch.setitem(find_route.__globals__, "open_directions_for_library", Mock())

    if replacement is None:
        assert find_route(maps) is frame
    else:
        with pytest.raises(RuntimeError, match="screenshot and refreshed tree"):
            find_route(maps)
    maps.read.assert_called_with("maps-overview-image", view="both")


@pytest.mark.parametrize(
    ("transfer", "second_line"),
    [
        ("⻄单", "4号线⼤兴线"),
        ("军事博物馆", "9号线"),
    ],
)
def test_background_gate_reads_ordered_itinerary_from_maps_pdfkit_text(transfer, second_line):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    details = run_path(str(harness))["printed_details"]
    # PDFKit rendering evidence for the first variant and real SDK itinerary
    # records for the second. Render both in the observed PDFKit line format.
    addresses = "北京市 ⻓安街北侧 北京市 中关村南⼤街33 号(近\n⻄直⻔外⼤街)"
    page_one = f"步⾏⾄天安⻔东地铁站\n乘坐1号线⼋通线地铁\n在{transfer}下⻋\n乘坐{second_line}地铁\n{addresses}"
    page_two = f"在国家图书馆下⻋\n步⾏⾄⽬的地\n到达\n中国国家图书馆\n{addresses}"
    pages = page_one + "\n" + page_two
    assert details(pages) == [
        "步行至天安门东地铁站",
        "乘坐1号线八通线地铁",
        f"在{transfer.replace('⻄', '西')}下车",
        f"乘坐{second_line.replace('⼤', '大')}地铁",
        "在国家图书馆下车",
        "步行至目的地",
        "到达",
        "中国国家图书馆",
    ]
    invalid_itineraries = [
        page_two + "\n" + page_one,
        pages.replace("⻓安街北侧", "⻓安街南侧"),
        pages.replace("中关村南⼤街33", "中关村南⼤街34"),
        pages.replace("在国家图书馆下⻋", "在⽩⽯桥南下⻋"),
        pages.replace(f"在{transfer}下⻋\n", ""),
        pages.replace("在国家图书馆下⻋", "在其他站下⻋\n在国家图书馆下⻋"),
    ]
    for invalid in invalid_itineraries:
        with pytest.raises(RuntimeError, match="complete expected subway itinerary"):
            details(invalid)


def test_background_gate_rejects_a_transient_system_panel_without_a_focus_or_layer_change():
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    summary = run_path(str(harness))["DesktopMonitor"].summary
    timing = {"firstSampleGapMs": 20, "maxGapMs": 24, "lastSampleGapMs": 19}
    stable = {
        "pid": 10, "guardPresent": True, "overlapAbove": [], "overlappingTargetPids": [20],
        "overlappingTargetWindowIDs": [201], "clipboard": 3,
    }
    windows = [
        {"event": "start", "pid": 10, "clipboard": 3},
        {"event": "state", "state": stable},
        {"event": "state", "state": {**stable, "systemWindowIDs": [8853]}},
        {"event": "state", "state": stable},
        {"event": "end", "samples": 3, "cursorMovedSamples": 0, **timing},
    ]
    focus = [
        {"event": "start", "known": True},
        {"event": "end", "samples": 3, "known": 3, "confirmedChangedSamples": 0, **timing},
    ]

    detected = summary(windows, focus, (201,))
    assert detected["status"] == "interference"
    assert detected["system_window_ids"] == [8853]
    assert summary(windows[:2] + windows[3:], focus, (201,))["status"] == "pass"


@pytest.mark.parametrize(
    ("known", "confirmed_changes", "sample_pid", "status"),
    [
        (2, 1, 10, "interference"),
        (2, 0, 10, "inconclusive"),
        (3, 0, 10, "pass"),
        (3, 0, -1, "inconclusive"),
        (3, 0, 11, "interference"),
        (2, 1, -1, "interference"),
    ],
)
def test_background_gate_distinguishes_lost_samples_from_confirmed_changes(known, confirmed_changes, sample_pid, status):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    summary = run_path(str(harness))["DesktopMonitor"].summary
    windows = [
        {"event": "start", "pid": 10, "clipboard": 3},
        {
            "event": "state",
            "state": {
                "pid": sample_pid,
                "guardPresent": True,
                "overlapAbove": [],
                "overlappingTargetPids": [20, 30],
                "overlappingTargetWindowIDs": [201, 301],
                "clipboard": 3,
            },
        },
        {"event": "end", "samples": 3, "cursorMovedSamples": 0, "maxGapMs": 25,
         "firstSampleGapMs": 1, "lastSampleGapMs": 25},
    ]
    focus = [
        {"event": "start", "known": True},
        {
            "event": "end",
            "samples": 3,
            "known": known,
            "changedSamples": 3 - known + confirmed_changes,
            "confirmedChangedSamples": confirmed_changes,
            "maxGapMs": 80,
            "firstSampleGapMs": 1,
            "lastSampleGapMs": 80,
        },
    ]
    result = summary(windows, focus, (201, 301))
    assert result["status"] == status
    assert result["focus_differs_samples"] == confirmed_changes


@pytest.mark.parametrize(
    ("target_windows", "last_sample", "verdict"),
    [
        ((201, 301), {"overlappingTargetWindowIDs": [201, 301]}, "pass"),
        ((201, 301), {"overlappingTargetWindowIDs": [202, 301]}, "inconclusive"),
        ((201, 301), {}, "inconclusive"),
        ((201, 301), {"overlappingTargetWindowIDs": None}, "inconclusive"),
        ((201, None), {"overlappingTargetWindowIDs": [201, 301]}, "inconclusive"),
    ],
)
def test_background_gate_requires_both_exact_original_windows_throughout(target_windows, last_sample, verdict):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    summary = run_path(str(harness))["DesktopMonitor"].summary
    stable = {"pid": 10, "guardPresent": True, "overlapAbove": [], "overlappingTargetPids": [20, 30], "clipboard": 3}
    windows = [
        {"event": "start", "pid": 10, "clipboard": 3},
        {"event": "state", "state": {**stable, "overlappingTargetWindowIDs": [201, 301]}},
        {"event": "state", "state": {**stable, **last_sample}},
        {"event": "end", "samples": 3, "cursorMovedSamples": 0, "maxGapMs": 25,
         "firstSampleGapMs": 1, "lastSampleGapMs": 25},
    ]
    focus = [{"event": "start", "known": True}, {"event": "end", "samples": 3, "known": 3,
                                               "maxGapMs": 80, "firstSampleGapMs": 1, "lastSampleGapMs": 80}]
    assert summary(windows, focus, target_windows)["status"] == verdict


@pytest.mark.parametrize(
    ("stream", "field", "value", "verdict"),
    [
        ("window", "maxGapMs", 250, "pass"),
        ("window", "maxGapMs", 24_000, "inconclusive"),
        ("window", "firstSampleGapMs", 251, "inconclusive"),
        ("window", "lastSampleGapMs", 251, "inconclusive"),
        ("focus", "maxGapMs", 251, "inconclusive"),
        ("focus", "firstSampleGapMs", 251, "inconclusive"),
        ("focus", "lastSampleGapMs", 251, "inconclusive"),
        ("focus", "lastSampleGapMs", None, "inconclusive"),
        ("window", "maxGapMs", float("nan"), "inconclusive"),
    ],
)
def test_background_gate_rejects_unobserved_intervals(stream, field, value, verdict):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    summary = run_path(str(harness))["DesktopMonitor"].summary
    timing = {"maxGapMs": 100, "firstSampleGapMs": 1, "lastSampleGapMs": 25}
    window_end = {"event": "end", "samples": 3, "cursorMovedSamples": 0, **timing}
    focus_end = {"event": "end", "samples": 3, "known": 3, "confirmedChangedSamples": 0, **timing}
    affected = window_end if stream == "window" else focus_end
    if value is None:
        affected.pop(field)
    else:
        affected[field] = value
    state = {"pid": 10, "guardPresent": True, "overlapAbove": [], "overlappingTargetPids": [20, 30],
             "overlappingTargetWindowIDs": [201, 301], "clipboard": 3}
    windows = [{"event": "start", "pid": 10, "clipboard": 3}, {"event": "state", "state": state}, window_end]
    focus = [{"event": "start", "known": True}, focus_end]
    assert summary(windows, focus, (201, 301))["status"] == verdict

    focus_end["confirmedChangedSamples"] = 1
    assert summary(windows, focus, (201, 301))["status"] == "interference"


@pytest.mark.parametrize("picker", [False, True])
def test_background_gate_correlates_physical_wid_to_current_sdk_capture_binding(tmp_path, picker):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    journal = run_path(str(harness))["Journal"](tmp_path)
    bound = {"session": "native-session", "instance": "instance-1", "rootWindow": "target", "surface": "surface-1"}
    sibling = {**bound, "rootWindow": "other", "surface": "surface-2", "instance": "instance-2"}

    def reply(request, trace, binding):
        journal.diagnostic({"kind": "command_end", "method": "capture", "status": "ok", "id": request,
                            "traceId": trace, "result": {"kind": "capture", "binding": binding}})

    def joined(request, trace, window):
        event = (
            {"kind": "window_picker_capture", "phase": "pixelsReady"} if picker
            else {"kind": "window_capture_join", "phase": "joined", "outcome": "ok"}
        )
        journal.diagnostic({"kind": "backend_diagnostic", "requestId": request, "traceId": trace,
                            "value": {**event, "window": window}})

    reply(7, "exact", bound)
    reply(8, "sibling", sibling)
    joined(8, "sibling", 202)
    joined(7, "wrong-request", 202)
    assert journal.physical_windows({"maps": bound})[0] == {"maps": None}
    joined(7, "exact", 201)
    assert journal.physical_windows({"maps": bound, "obsidian": sibling})[0] == {"maps": 201, "obsidian": 202}
    joined(7, "exact", 202)
    assert journal.physical_windows({"maps": bound})[0] == {"maps": None}


@pytest.mark.parametrize(("snapshot", "error"), [
    ({"event": "clear", "pid": 709, "sampledAtNs": 1_010_000_000, "systemWindowIDs": []}, None),
    ({"event": "error", "pid": 721, "reason": "preexisting_system_window", "systemWindowIDs": [12160],
      "detail": "A system permission host is already visible"}, "permission host"),
    ({"event": "error", "reason": "desktop_unknown", "detail": "The desktop permission state could not be observed"},
     "could not be observed"),
    ({"event": "clear", "pid": 709, "sampledAtNs": 900_000_000, "systemWindowIDs": []}, "recent clear"),
    ({"event": "clear", "pid": 709, "sampledAtNs": 1_210_000_000, "systemWindowIDs": []}, "recent clear"),
    ({"event": "clear", "sampledAtNs": 1_010_000_000, "systemWindowIDs": []}, "recent clear"),
])
def test_picker_admission_requires_a_recent_clear_independent_snapshot(tmp_path, monkeypatch, snapshot, error):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    desktop = run_path(str(harness))["DesktopMonitor"](tmp_path)
    runtime = desktop.require_picker_admission.__func__.__globals__
    command = Mock(return_value=json.dumps(snapshot).encode())
    build = Mock()
    monkeypatch.setitem(runtime, "subprocess", SimpleNamespace(run=build, check_output=command))
    monkeypatch.setitem(runtime, "observer_time_ns", lambda: 1_200_000_000)
    if error:
        with pytest.raises(RuntimeError, match=error):
            desktop.require_picker_admission()
    else:
        assert desktop.require_picker_admission() == snapshot
    command.assert_called_once_with([str(tmp_path / "observer"), "picker-admission"], timeout=5)
    assert json.loads((tmp_path / "picker-admission.json").read_text()) == snapshot
    assert desktop.observer_executable() == tmp_path / "observer"
    build.assert_called_once()


@pytest.mark.parametrize(("tail", "desktop_status", "tail_status"), [
    ("stable", "pass", "pass"),
    ("late-system-window", "interference", "pass"),
    ("pre-exit-only", "pass", "inconclusive"),
    ("focus-stalled", "pass", "inconclusive"),
])
def test_picker_desktop_proves_observer_coverage_after_the_exact_driver_close(
    tmp_path, monkeypatch, tail, desktop_status, tail_status,
):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    monitor = run_path(str(harness))["DesktopMonitor"](tmp_path)
    now = closed = 10_000_000_000
    monitor.picker_driver_closed_ns = closed
    runtime = monitor.finish.__func__.__globals__

    def append(name, row):
        with (tmp_path / (name + ".jsonl")).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row) + "\n")

    state = {"pid": 709, "guardPresent": True, "overlapAbove": [], "overlappingTargetPids": [55],
             "overlappingTargetWindowIDs": [201], "systemWindowIDs": [], "clipboard": 0}
    append("windows", {"event": "start", "pid": 709, "clipboard": 0})
    append("windows", {"event": "state", "sampledAtNs": closed - 10_000_000, "state": state})
    append("focus", {"event": "start", "known": True})
    append("focus", {"event": "focus", "sampledAtNs": closed - 10_000_000, "state": "stable"})
    next_sample = closed + 40_000_000

    def sleep_for(seconds):
        nonlocal now, next_sample
        now += round(seconds * 1_000_000_000)
        if tail == "pre-exit-only":
            return
        while next_sample <= now:
            if tail == "late-system-window" and next_sample == closed + 1_040_000_000:
                append("windows", {"event": "state", "sampledAtNs": next_sample,
                                   "state": {**state, "systemWindowIDs": [12160]}})
            else:
                append("windows", {"event": "sample", "sampledAtNs": next_sample})
            if tail != "focus-stalled":
                append("focus", {"event": "sample", "sampledAtNs": next_sample})
            next_sample += 50_000_000

    fake_end = {"event": "end", "firstSampleGapMs": 20, "maxGapMs": 50, "lastSampleGapMs": 20, "samples": 100}

    def wait_for_observer(name, summary, *, timeout):
        assert monitor.stop.is_file()
        append(name, {**fake_end, **summary})

    monitor.processes = [
        SimpleNamespace(returncode=0, poll=lambda: None,
                        wait=lambda **kwargs: wait_for_observer("windows", {"cursorMovedSamples": 0}, **kwargs)),
        SimpleNamespace(returncode=0, poll=lambda: None,
                        wait=lambda **kwargs: wait_for_observer("focus", {"known": 100}, **kwargs)),
    ]
    monkeypatch.setitem(runtime, "observer_time_ns", lambda: now)
    monkeypatch.setitem(runtime, "sleep", sleep_for)
    result = monitor.finish([201])
    assert result["status"] == desktop_status
    assert result.get("post_exit", {"status": "pass"})["status"] == tail_status
    if tail_status == "pass":
        assert result["post_exit"]["window_duration_ms"] >= 5000
        assert result["post_exit"]["focus_duration_ms"] >= 5000


@pytest.mark.parametrize("fault", [None, "legacy-route", "wrong-owner", "wrong-driver", "discarded-image", "mixed-route"])
def test_picker_trial_requires_final_capture_from_the_prepared_window_and_driver(tmp_path, fault):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    journal = run_path(str(harness))["Journal"](tmp_path)
    journal.picker_scope = (123, {201: 55})
    binding = {"session": "session", "instance": "maps", "rootWindow": "original", "surface": "surface"}
    payload = BytesIO()
    Image.new("RGB", (2, 2)).save(payload, format="PNG")
    stamp = {"id": "final-image", "kind": "window", "scope": "surface", "startedAt": 1, "completedAt": 2,
             "width": 2, "height": 2}
    image = decode_capture({**stamp, "png": base64.b64encode(payload.getvalue()).decode()}, "window", "surface")
    trace = "current-capture"
    journal.diagnostic({"kind": "command_start", "method": "capture", "id": 7, "traceId": trace})

    def native(value, *, driver=123):
        journal.diagnostic({"kind": "backend_diagnostic", "pid": driver, "traceId": trace, "requestId": 7,
                            "value": {"window": 201, **value}})

    if fault in {"legacy-route", "mixed-route"}:
        native({"kind": "window_capture_join", "phase": "joined", "outcome": "ok"})
    if fault != "legacy-route":
        native({"kind": "window_picker_capture", "phase": "pixelsReady", "pid": 55})
        native({"kind": "window_picker_capture", "phase": "deliveryValidated", "pid": 55,
                "captureID": "prior-image"})
        native({
            "kind": "window_picker_capture", "phase": "deliveryValidated",
            "pid": 56 if fault == "wrong-owner" else 55,
            "captureID": "discarded-image" if fault == "discarded-image" else "final-image",
        }, driver=124 if fault == "wrong-driver" else 123)
    journal.diagnostic({"kind": "command_end", "method": "capture", "status": "ok", "id": 7, "traceId": trace,
                        "result": {"kind": "capture", "binding": binding, "image": stamp}})
    frame = SimpleNamespace(screenshot=image)
    if fault:
        with pytest.raises(RuntimeError, match="authorized picker capture"):
            journal.require_delivered_capture("maps-overview-image", frame, binding, frozenset(), 201)
        assert journal.physical_windows({"maps": binding})[0] == {"maps": None}
    else:
        journal.require_delivered_capture("maps-overview-image", frame, binding, frozenset(), 201)
        delivered = journal.delivered_captures["maps-overview-image"]
        assert delivered["picker"] == {"windowID": 201, "ownerPID": 55, "driverPID": 123, "capture": "final-image"}
        assert journal.physical_windows({"maps": binding})[0] == {"maps": 201}


@pytest.mark.parametrize("fault", [
    None, "later-piece", "earlier-piece", "old-root", "wrong-wid", "wrong-binding", "wrong-canvas",
    "duplicate-root", "unconfirmed-root", "wrong-ax-root", "permission-prompt", "canvas-initial",
    "canvas-reopened", "obsidian-reopened", "canvas-reopened-stale", "obsidian-reopened-wrong-window",
    "separate-window-reference",
])
def test_maps_gate_uses_the_uncovered_original_piece_of_the_delivered_composite(tmp_path, monkeypatch, fault):
    from computer_use.interaction.read.presentation.headers import ImageHeader, captured_metadata

    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    workflow = run_path(str(harness))
    journal = workflow["Journal"](tmp_path)
    monkeypatch.setitem(journal.perform.__globals__, "observer_time_ns", count(1).__next__)
    bound = {"session": "session", "instance": "instance", "rootWindow": "maps", "surface": "maps-surface"}
    png = BytesIO()
    Image.new("RGB", (300, 180)).save(png, format="PNG")
    canvas = {"id": "canvas:current", "kind": "window", "scope": "ui:maps-surface:3",
              "width": 300, "height": 180, "startedAt": 1, "completedAt": 3}
    image = decode_capture({**canvas, "png": base64.b64encode(png.getvalue()).decode()}, "window", canvas["scope"])
    root = {"id": "native-root", "kind": "window", "scope": "maps-surface",
            "width": 200, "height": 120, "startedAt": 1, "completedAt": 2}
    coordinates = {"space": "window-pixels", "origin": "top-left", "nativeSpace": "screen-points",
                   "toNative": [0.5, 0, 0, 0.5, 90, 60]}
    target = {"session": "session", "instance": "instance", "root_window": "maps", "surface": "maps-surface",
              "node": None, "capture": "native-root"}
    if fault == "wrong-binding":
        target["root_window"] = "other"
    window_ref = 1 if fault == "separate-window-reference" else 3
    root_entry = {"window": "maps", "ref": window_ref,
                  "displayed": True, "scopeConfirmed": fault != "unconfirmed-root",
                  "target": target, "coordinates": coordinates, "capture": root}
    child_entry = {"window": "indicator", "ref": 4, "displayed": True, "scopeConfirmed": False}
    captures = (root_entry, child_entry, root_entry) if fault == "duplicate-root" else (root_entry, child_entry)
    root_piece = ("maps", (40, 30, 160, 96))
    child_box = (130, 70, 20, 20) if fault in {"later-piece", "earlier-piece"} else (60, 45, 20, 12)
    child_piece = ("indicator", child_box)
    pieces = (child_piece, root_piece) if fault == "earlier-piece" else (root_piece, child_piece)
    details = captured_metadata(ImageHeader(
        "composite", (window_ref, 4), True, captures,
        {**canvas, "id": "canvas:old"} if fault == "wrong-canvas" else canvas,
        pieces,
    ))

    def read_details(element=None, **_):
        if element is None:
            return SimpleNamespace(text=details, next=None)
        assert element == 3
        scope = list(bound.values())
        if fault == "wrong-ax-root":
            scope[2] = "a-different-window"
        return SimpleNamespace(text="Source: " + json.dumps({"backend": "macos", "session": "session", "scope": scope}), next=None)

    frame = SimpleNamespace(screenshot=image, text="3 standard window 地图\n    76 text 45分钟 · ¥4", read_details=read_details)
    request = {"id": 7, "traceId": "actual-root"}
    journal.diagnostic({"kind": "command_start", "method": "capture", **request})
    journal.diagnostic({"kind": "command_end", "method": "capture", "status": "ok", **request,
                        "result": {"kind": "capture", "binding": bound, "image": root, "coordinates": coordinates}})
    journal.diagnostic({"kind": "backend_diagnostic", "requestId": 7, "traceId": "actual-root",
                        "value": {"kind": "window_capture_join", "phase": "joined", "outcome": "ok",
                                  "window": 7802 if fault in {"wrong-wid", "obsidian-reopened-wrong-window"} else 7801}})
    earlier = frozenset({(7, "actual-root")} if fault in {"old-root", "canvas-reopened-stale"} else ())
    name = {
        "canvas-initial": "original-background-canvas", "canvas-reopened": "reopened", "obsidian-reopened": "obsidian-reopened-image",
        "canvas-reopened-stale": "reopened", "obsidian-reopened-wrong-window": "obsidian-reopened-image",
    }.get(fault, "maps-overview-image")
    if fault in {"canvas-initial", "canvas-reopened", "obsidian-reopened", "separate-window-reference"}:
        journal.require_delivered_capture(name, frame, bound, earlier, 7801)
        proof = journal.delivered_captures[name]
        assert (proof["windowID"], proof["root_piece"], proof["covering_pieces"]) == (7801, [40, 30, 160, 96], [[60, 45, 20, 12]])
        assert proof["root_ref"] == 3
        return
    if fault not in {None, "later-piece", "earlier-piece", "permission-prompt"}:
        with pytest.raises(RuntimeError, match="exact current capture|physical window"):
            journal.require_delivered_capture(name, frame, bound, earlier, 7801)
        return

    journal.require_delivered_capture(name, frame, bound, earlier, 7801)
    proof = journal.delivered_captures[name]
    assert proof["capture"] == "canvas:current"
    assert proof["native_capture"] == "native-root" and proof["windowID"] == 7801
    assert proof["sha256"] == sha256(image).hexdigest()
    open_details = workflow["open_details"]
    rectangles = {3: {"x": 110, "y": 80, "width": 100, "height": 60},
                  76: {"x": 125, "y": 100, "width": 75, "height": 20}}
    monkeypatch.setitem(open_details.__globals__, "bounds", lambda _, ref: rectangles[ref])
    app = Mock()
    maps = workflow["TargetWindow"](app, 3, journal, live_window_frame=Mock(return_value=(110, 80, 100, 60)))
    monkeypatch.setitem(open_details.__globals__, "visible_route_details", lambda _: ["steps"])
    app.read.return_value = SimpleNamespace(text="", screenshot=None)
    if fault == "later-piece":
        with pytest.raises(RuntimeError, match="covers the point"):
            open_details(maps, frame, None)
        app.point.assert_not_called()
    elif fault == "permission-prompt":
        (tmp_path / "windows.jsonl").write_text(
            json.dumps({"event": "state", "state": {"systemWindowIDs": [12160]}}) + "\n",
            encoding="utf-8",
        )
        journal.before_action = workflow["DesktopMonitor"](tmp_path).require_no_interference
        with pytest.raises(RuntimeError, match="system permission window"):
            open_details(maps, frame, None)
        app.click.assert_not_called()
    else:
        assert open_details(maps, frame, None) == ["steps"]
        app.point.assert_called_once_with((132.8, 78.0), window=3)
        app.click.assert_called_once_with(at=app.point.return_value, force_pointer=False)
        assert journal.detail_anchor == {
            "capture": "canvas:current", "windowID": 7801, "window_point": (58, 30), "window_extent": (100, 60),
            "image_point": (132.8, 78.0),
        }


@pytest.mark.parametrize(
    ("expected_build", "correct_process", "capture_fault", "detail_proof", "accepted"),
    [
        ("candidate", True, None, "ordinary", True), ("other", True, None, "ordinary", False),
        (None, True, None, "ordinary", True), ("candidate", False, None, "ordinary", False),
        ("missing-engine", True, None, "ordinary", False), ("different-engine", True, None, "ordinary", False),
        ("candidate", True, "old-maps", "ordinary", False), ("candidate", True, "inflight-maps", "ordinary", False),
        ("candidate", True, "wrong-maps-scope", "ordinary", False), ("candidate", True, "wrong-maps-wid", "ordinary", False),
        ("candidate", True, "old-obsidian", "ordinary", False),
        ("candidate", True, None, "print-preview", True), ("candidate", True, None, "missing-click", True),
        ("candidate", True, None, "wrong-window", True), ("candidate", True, None, "other-request", True),
        ("candidate", True, None, "raised-and-returned", True), ("candidate", True, None, "two-pairs", True),
        ("candidate", True, None, "process-raised-and-returned", True),
        ("candidate", True, None, "missing-render", True), ("candidate", True, None, "wrong-point", True),
        ("candidate", True, None, "point-after-call", True), ("candidate", True, None, "late-window-translation", True),
        ("candidate", True, None, "picker-drained", True), ("candidate", True, None, "picker-stop-failed", True),
        ("candidate", True, None, "picker-drained-without-tail", True),
        ("candidate", True, None, "picker-user-stopped", True), ("candidate", True, None, "picker-retried-stop", True),
        ("candidate", True, None, "picker-forced-exit", True), ("candidate", True, None, "picker-no-shutdown", True),
        ("candidate", True, None, "picker-other-interruption", True),
        ("candidate", True, None, "picker-preexisting-permission", False),
        ("candidate", True, None, "picker-failed-before-capture", False),
        ("candidate", True, None, "failed-before-capture", False),
        ("source-parent", True, None, "ordinary", True), ("source-parent", False, None, "ordinary", False),
        ("source-parent", True, None, "missing-click", True), ("source-parent", True, None, "missing-render", True),
        ("source-parent", True, None, "changed-read-engine", False),
        ("source-parent", True, None, "interfered-desktop", False), ("source-parent", True, None, "incomplete-desktop", False),
        ("parent-as-wheel", True, None, "ordinary", False),
    ],
)
def test_maps_gate_verifies_running_driver_and_delivered_capture(
    monkeypatch, tmp_path, expected_build, correct_process, capture_fault, detail_proof, accepted,
):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    run = run_path(str(harness))["run"]
    driver, other = tmp_path / "candidate-driver", tmp_path / "different-driver"
    if expected_build == "parent-as-wheel":
        driver = tmp_path / "os_adapter/macos/.build/parent/computer-use-driver"
        driver.parent.mkdir(parents=True)
    for path in (driver, other):
        path.write_bytes(b"same driver contents")
    driver_sha = sha256(driver.read_bytes()).hexdigest()
    engine_sha = sha256(b"loaded read engine").hexdigest()
    proof = None
    source_proof = None
    source_runtime = {
        "source": {"head": "1234", "source_sha256": "a" * 64},
        "sdk_module": str(tmp_path / "src/computer_use_engine/__init__.py"), "expected_protocol": 6,
        "driver": {"command": str(driver), "sha256": driver_sha},
        "read_engine": {"module": str(tmp_path / "_ax_read.dylib"), "sha256": engine_sha},
    }
    if expected_build == "source-parent":
        source_proof = tmp_path / "parent-runtime.json"
        source_proof.write_text(json.dumps(source_runtime))
    elif expected_build is not None:
        proof = tmp_path / "installed-tree-verification.json"
        build = {
            "wheel_sha256": sha256(b"candidate wheel").hexdigest(),
            "driver_sha256": "0" * 64 if expected_build == "other" else driver_sha,
        }
        if expected_build != "missing-engine":
            build["native_read_sha256"] = "1" * 64 if expected_build == "different-engine" else engine_sha
        proof.write_text(json.dumps(build))
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    (vault / "original.canvas").write_text('{"nodes": [], "edges": []}')

    active_diagnostic = None
    picker_case = detail_proof.startswith("picker-")
    picker_owners = {201: 55, 202: 56}
    admission_order = []

    def set_handler(handler):
        nonlocal active_diagnostic
        active_diagnostic = handler

    def native(value, pid=123, **envelope):
        active_diagnostic({"kind": "backend_diagnostic", "pid": pid, "value": value, **envelope})

    def picker_admission():
        admission_order.append("permission observation")
        if detail_proof == "picker-preexisting-permission":
            raise RuntimeError("A system permission host is already visible")
        return {"event": "clear", "systemWindowIDs": []}

    def prepare_picker(_computer, windows):
        admission_order.append("picker preparation")
        assert dict(windows) == picker_owners
        for wid, owner in windows:
            native({"kind": "window_sharing_started", "window": wid, "pid": owner})

    def binding_for(app_id):
        return {key: f"{key}-{app_id}" for key in ("instance", "rootWindow", "surface")} | {"session": "session"}

    png = BytesIO()
    Image.new("RGB", (2, 2), "blue").save(png, format="PNG")
    png_data = base64.b64encode(png.getvalue()).decode()

    def capture(app_id, request, *, start=True, finish=True, binding=None, window=None):
        binding = binding or binding_for(app_id)
        window = window or 200 + app_id
        trace = f"trace-{request}"
        native_stamp = {"id": f"capture-{request}", "kind": "window", "scope": binding["surface"],
                        "startedAt": request, "completedAt": request + 1, "width": 2, "height": 2}
        if start:
            active_diagnostic({"kind": "command_start", "method": "capture", "traceId": trace, "id": request})
        if finish:
            if picker_case:
                native({"kind": "window_picker_capture", "phase": "deliveryValidated", "captureID": native_stamp["id"],
                        "window": window, "pid": picker_owners[window]}, traceId=trace, requestId=request)
            else:
                native({"kind": "window_capture_join", "phase": "joined", "outcome": "ok", "window": window},
                       traceId=trace, requestId=request)
            active_diagnostic({"kind": "command_end", "method": "capture", "status": "ok", "id": request,
                               "traceId": trace, "result": {"kind": "capture", "binding": binding, "image": native_stamp}})
        return decode_capture({**native_stamp, "png": png_data}, "window", binding["surface"])

    class ComputerStub:
        _controller = SimpleNamespace(transport=SimpleNamespace(_child=SimpleNamespace(pid=123)))

        def list_windows(self, *, app_name):
            return SimpleNamespace(windows=(SimpleNamespace(
                title=app_name, app_id=1 if app_name == "Maps" else 2, window_ref=2, app_is_foreground=False,
            ),))

        def app(self, app_id):
            old = None
            if (app_id, capture_fault) in ((1, "old-maps"), (2, "old-obsidian")):
                old = capture(app_id, app_id)
            elif app_id == 1 and capture_fault == "inflight-maps":
                capture(app_id, app_id, finish=False)

            def read(**_kwargs):
                fresh = capture(app_id, 10 + app_id, window=203 if app_id == 1 and capture_fault == "wrong-maps-wid" else None)
                if old is not None:
                    return SimpleNamespace(text="fixture", screenshot=old)
                if app_id == 1 and capture_fault == "inflight-maps":
                    fresh = capture(app_id, app_id, start=False)
                elif app_id == 1 and capture_fault == "wrong-maps-scope":
                    fresh = capture(app_id, 21, binding=binding_for(3), window=203)
                return SimpleNamespace(text="fixture", screenshot=fresh)

            return SimpleNamespace(read=read)

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            if picker_case and "picker preparation" in admission_order:
                if detail_proof in {"picker-stop-failed", "picker-retried-stop"}:
                    native({"kind": "window_sharing_stop_failed", "window": 201, "error": "failed to end stream"})
                if detail_proof in {"picker-user-stopped", "picker-other-interruption"}:
                    native({"kind": "window_sharing_interrupted", "window": 201,
                            "userStopped": detail_proof == "picker-user-stopped"})
                elif detail_proof != "picker-stop-failed":
                    native({"kind": "window_sharing_stopped", "window": 201})
                native({"kind": "window_sharing_stopped", "window": 202})
                if detail_proof != "picker-no-shutdown":
                    native({"kind": "driver_shutdown", "code": 0})
                if detail_proof == "picker-forced-exit":
                    active_diagnostic({"kind": "driver_forced_exit", "pid": 123})

    route = Mock(side_effect=lambda maps: maps.read("maps-overview-image", view="both"))
    raw_clock = 1_080_000_000

    def open_info(maps, *_args):
        capture = maps.journal.delivered_captures["maps-overview-image"]
        maps.journal.detail_anchor = {
            "capture": capture["capture"], "windowID": 201, "window_point": (125, 65), "window_extent": (1000, 800),
        }

        def click():
            nonlocal raw_clock
            trace = "current-click"
            active_diagnostic({"kind": "command_start", "method": "execute", "id": 50, "traceId": trace})
            if detail_proof == "missing-click":
                return
            request = 51 if detail_proof == "other-request" else 50
            wid = 203 if detail_proof == "wrong-window" else 201
            activity = {
                "kind": "input_activity", "activityId": "click-1", "intent": "click", "command": "pointer_sequence",
                "globalInputAllowed": False,
            }
            phases = [{"phase": "begin"}]
            for effect_id, event_type in enumerate([1, 2] * (2 if detail_proof == "two-pairs" else 1), start=1):
                packet = {
                    "effectId": effect_id, "device": "mouse", "transport": "process", "mechanism": "CGEvent.postToPid",
                    "window": wid, "targetPID": 55, "recipientPID": 55, "presenterPID": 55, "eventType": event_type,
                    "point": {"x": 725 if detail_proof == "wrong-point" else 225, "y": 265},
                    "stage": "input" if event_type == 1 else "cleanup",
                    "pointerEvent": {"button": 0, "clickCount": 1, "flags": 0, "addressedPID": 55, "handlingWindow": wid},
                    "targetWindowRaisedOverForeground": "no",
                }
                phases.append({**packet, "phase": "willCall"})
                phases.append({**packet, "phase": "didReturn", "nativeInvoked": True})
            phases.append({
                "phase": "end", "dispatch": "dispatched", "cleanup": "complete", "pendingEffects": [],
                "foregroundChanged": "no",
                "targetWindowRaisedOverForeground": "yes" if detail_proof == "raised-and-returned" else "no",
            })
            if detail_proof == "process-raised-and-returned":
                phases[-1].update(processWindowRaisedOverForeground="yes", newlyOverlappingProcessWindowIDs=[202])
            for sequence, phase in enumerate(phases, start=1):
                stamp = 1_090_000_000 + sequence * 10_000_000
                if detail_proof == "point-after-call":
                    stamp += 1_000_000_000
                active_diagnostic({
                    "kind": "backend_diagnostic", "pid": 123, "requestId": request, "traceId": trace,
                    "value": {**activity, **phase, "sequence": sequence, "monotonicNs": stamp},
                })
            current_window = [100, 200, 1000, 800]
            last_move = 1_125_000_000 if detail_proof == "late-window-translation" else 1_105_000_000
            samples = [
                {"event": "state", "sampledAtNs": 1_070_000_000,
                 "state": {"overlappingTargetFrames": {"201": [0, 0, 1000, 800]}}},
                {"event": "state", "sampledAtNs": last_move,
                 "state": {"overlappingTargetFrames": {"201": current_window}}},
                {"event": "sample", "sampledAtNs": 1_130_000_000},
            ]
            (maps.journal.directory / "windows.jsonl").write_text(
                "".join(json.dumps(sample) + "\n" for sample in samples), encoding="utf-8",
            )
            raw_clock = 1_200_000_000

        maps.journal.perform("maps-open-detail-hotspot", click)
        return ["route details"]

    def reopen(obsidian, *_args):
        obsidian.read("obsidian-reopened-image", view="both")
        obsidian.journal.reopened_attachment_render = {"status": "inconclusive" if detail_proof == "missing-render" else "pass"}
        return {"type": "file"}

    def finish_desktop(_ids):
        if detail_proof.endswith("failed-before-capture"):
            ids = tuple(_ids)
            return {"status": "pass" if set(ids) == {201, 202} else "inconclusive"}
        desktop_status = {"interfered-desktop": "interference", "incomplete-desktop": "inconclusive"}
        result = {"status": desktop_status.get(detail_proof, "pass")}
        closed = desktop.picker_driver_closed_ns
        if closed is not None:
            assert closed == raw_clock
            if detail_proof != "picker-drained-without-tail":
                result["post_exit"] = {
                    "status": "pass", "driver_closed_ns": closed,
                    "window_duration_ms": 5000, "focus_duration_ms": 5000,
                }
        return result

    desktop = SimpleNamespace(
        start=lambda: admission_order.append("guarded session monitoring"), finish=finish_desktop,
        window_identity=lambda wid, *_args, **_kwargs: (picker_owners[wid], 1.0, (0, 0, 1000, 800)),
        require_no_interference=lambda: None, require_picker_admission=picker_admission, picker_driver_closed_ns=None,
    )
    replacements = {
        "Computer": lambda **_kwargs: ComputerStub(),
        "DesktopMonitor": lambda _output: desktop,
        "prepare_window_sharing": prepare_picker,
        "find_maps_window": lambda _computer, choices, *_args: choices[0],
        "observed_binding": lambda _computer, choice: binding_for(choice.app_id),
        "runtime_snapshot": lambda _root: {"driver": {"command": str(driver), "sha256": driver_sha}},
        "read_engine_snapshot": lambda: (
            {**source_runtime["read_engine"], "sha256": "0" * 64} if detail_proof == "changed-read-engine"
            else source_runtime["read_engine"] if source_proof else
            {"sha256": None if expected_build == "missing-engine" else engine_sha}
        ),
        "driver_process_path": lambda _pid: driver if correct_process else other,
        "observer_time_ns": lambda: raw_clock,
        "find_route": route,
        "open_details": Mock(side_effect=open_info),
        "details_from_print_preview": Mock(return_value=["printed route details"]),
        "make_board": lambda _app, root, title: root / (title + ".canvas"),
        "import_and_reopen": reopen,
        "set_diagnostic_handler": set_handler,
    }
    if detail_proof.endswith("failed-before-capture"):
        replacements["make_board"] = Mock(side_effect=RuntimeError("File chooser did not filter"))
    if source_proof:
        replacements["source_parent_runtime_snapshot"] = lambda _root: source_runtime
    for name, replacement in replacements.items():
        monkeypatch.setitem(run.__globals__, name, replacement)
    result = run(SimpleNamespace(
        vault=vault, title="new-board", existing_board=None, switch_away="original", output=tmp_path / "result",
        maps_name="Maps", maps_title="Maps", obsidian_title="Obsidian", maps_ref=None, obsidian_ref=None,
        details_from_print_preview=detail_proof == "print-preview", detail_pixel=None, installation_proof=proof, maps_wid=201,
        picker_window=tuple(picker_owners.items()) if picker_case else (), source_parent_proof=source_proof,
    ))

    assert result["passed"] is accepted
    if detail_proof.endswith("failed-before-capture"):
        assert result["error"] == "File chooser did not filter" and result["passed"] is False
        assert result["physical_targets"] == {"maps": 201, "obsidian": 202 if picker_case else None}
        assert result["desktop"]["status"] == ("pass" if picker_case else "inconclusive")
        evidence = json.loads((tmp_path / "result" / "capture-window-evidence.json").read_text())
        assert evidence["obsidian"]["captures"] == []
        return
    if expected_build == "parent-as-wheel":
        assert result["release_passed"] is False
        assert "Use source-parent proof" in result["error"]
        route.assert_not_called()
        return
    if source_proof:
        assert result["source_background_passed"] is (accepted and detail_proof == "ordinary")
        assert result["release_passed"] is False
        if accepted:
            evidence = result["source_background_evidence"]
            assert evidence["maps_click"]["status"] == ("inconclusive" if detail_proof == "missing-click" else "pass")
            assert evidence["reopened_attachment"]["status"] == ("inconclusive" if detail_proof == "missing-render" else "pass")
        elif not correct_process:
            route.assert_not_called()
            assert "running native driver path" in result["error"]
        elif detail_proof in {"interfered-desktop", "incomplete-desktop"}:
            route.assert_called_once()
            assert result["effect_verified"] is True
            assert result["desktop"]["status"] == ("interference" if detail_proof == "interfered-desktop" else "inconclusive")
            assert result["source_background_evidence"]["reopened_attachment"]["status"] == "pass"
            assert result["source_background_evidence"]["maps_click"]["status"] == "pass"
        else:
            route.assert_called_once()
            assert "loaded native read engine" in result["error"]
        return
    if detail_proof == "picker-preexisting-permission":
        assert result["physical_targets"] == {"maps": None, "obsidian": None}
        assert admission_order == ["permission observation"]
        assert "permission host is already visible" in result["error"]
        route.assert_not_called()
        return
    release_verdict = result.get("release_passed", result["passed"])
    expected_release = "ordinary", "picker-drained", "picker-user-stopped", "picker-retried-stop"
    assert release_verdict is (accepted and expected_build == "candidate" and detail_proof in expected_release)
    if picker_case:
        assert admission_order == ["permission observation", "picker preparation", "guarded session monitoring"]
        cleanup_passed = detail_proof in expected_release or detail_proof == "picker-drained-without-tail"
        assert result["picker_cleanup"]["status"] == ("pass" if cleanup_passed else "inconclusive")
        if detail_proof == "picker-drained-without-tail":
            assert "post_exit" not in result["desktop"]
    if accepted:
        route.assert_called_once()
        assert result["running_driver"] == {"pid": 123, "path": str(driver), "sha256": driver_sha}
        assert result["read_engine"]["sha256"] == engine_sha
        if detail_proof == "process-raised-and-returned":
            assert result["release_evidence"]["maps_click"]["status"] == "interference"
        if expected_build == "candidate" and detail_proof in {"ordinary", "wrong-point", "late-window-translation"}:
            click = result["release_evidence"]["maps_click"]
            assert click["status"] == ("pass" if detail_proof == "ordinary" else "inconclusive")
            assert click["anchor"]["window_point"] == (125, 65)
            assert click["press_interval_ns"] == (1_110_000_000, 1_120_000_000)
            last_sample, actual_frame = click["window_samples_at_press"][-1]
            assert last_sample == (1_125_000_000 if detail_proof == "late-window-translation" else 1_130_000_000)
            assert actual_frame == [100, 200, 1000, 800]
        if detail_proof == "point-after-call":
            assert result["release_evidence"]["maps_click"]["reason"] == (
                "The Info point lacks current original window geometry evidence"
            )
    elif expected_build == "different-engine":
        route.assert_called_once()
        assert "loaded native read engine" in result["error"]
    elif capture_fault:
        route.assert_called_once()
        assert "physical window" in result["error"] or "exact current capture" in result["error"]
        if capture_fault != "old-obsidian":
            replacements["open_details"].assert_not_called()
            assert not list(vault.glob("路线总览-*.png"))
    else:
        route.assert_not_called()
        assert "installation proof" in result["error"] or "running native driver path" in result["error"]


@pytest.mark.parametrize("fault", [None, "environment", "checkout", "driver-path", "driver-digest", "read-engine", "source"])
def test_parent_background_proof_pins_the_exact_checkout_and_loaded_artifacts(monkeypatch, tmp_path, fault):
    from computer_use_native_tools.evaluation import provenance

    root = tmp_path / "checkout"
    driver = root / "os_adapter/macos/.build/parent/computer-use-driver"
    driver.parent.mkdir(parents=True)
    driver.write_bytes(b"local driver")
    (root / "pyproject.toml").touch()
    (root / "os_adapter/macos/Package.swift").touch()
    other = tmp_path / "other-checkout" / driver.name
    other.parent.mkdir()
    other.write_bytes(driver.read_bytes())
    sdk = root / "computer_use_engine/__init__.py"
    sdk.parent.mkdir()
    sdk.touch()
    engine = sdk.parent / "_ax_read.dylib"
    engine.write_bytes(b"loaded read engine")
    monkeypatch.setenv("COMPUTER_USE_MACOS_DRIVER", "parent" if fault != "environment" else "app")
    monkeypatch.setattr(provenance, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(provenance, "checkout_root", lambda: other.parent if fault == "checkout" else root)
    monkeypatch.setattr(provenance, "require_read_engine", Mock())
    expected = {
        "source": {"head": "1234", "source_sha256": "a" * 64},
        "driver": {"command": str(driver), "sha256": sha256(driver.read_bytes()).hexdigest()},
        "read_engine": {"module": str(engine), "sha256": sha256(engine.read_bytes()).hexdigest()},
        "sdk_module": str(sdk), "expected_protocol": 6,
    }
    runtime = json.loads(json.dumps(expected))
    if fault == "driver-path":
        runtime["driver"]["command"] = str(other)
    elif fault == "driver-digest":
        runtime["driver"]["sha256"] = "0" * 64
    elif fault == "read-engine":
        runtime["read_engine"]["sha256"] = "1" * 64
    elif fault == "source":
        runtime["source"]["source_sha256"] = "2" * 64
    monkeypatch.setattr(provenance, "runtime_snapshot", lambda _root: runtime)

    if fault in {"environment", "checkout", "driver-path"}:
        with pytest.raises(RuntimeError, match="source checkout|parent driver"):
            provenance.source_parent_runtime_snapshot(root)
        return
    measured = provenance.source_parent_runtime_snapshot(root)
    provenance.require_read_engine.assert_called_once_with()
    if fault:
        with pytest.raises(RuntimeError, match="source-parent proof"):
            provenance.verify_source_parent_proof(measured, expected)
    else:
        provenance.verify_source_parent_proof(measured, expected)


@pytest.mark.parametrize("source_passed", [True, False])
def test_strict_maps_cli_uses_source_parent_verdict(monkeypatch, tmp_path, source_passed):
    import sys

    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    main = run_path(str(harness))["main"]
    parent = tmp_path / "parent-runtime.json"
    run = Mock(return_value={"passed": True, "release_passed": False, "source_background_passed": source_passed})
    monkeypatch.setitem(main.__globals__, "run", run)
    monkeypatch.setattr(sys, "argv", [
        str(harness), "--source-parent-proof", str(parent), "--require-ordinary-background",
        "--maps-title", "Maps", "--obsidian-title", "Obsidian", "--vault", str(tmp_path),
        "--title", "New", "--switch-away", "Original", "--output", str(tmp_path / "result"),
    ])
    assert main() == (0 if source_passed else 1)
    assert run.call_args.args[0].source_parent_proof == parent


def test_background_gate_rebinds_by_title_in_current_catalogue_without_reusing_old_public_numbers():
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    loaded = run_path(str(harness))
    find_window, observed_binding = loaded["find_window"], loaded["observed_binding"]

    def catalogue(session, order):
        application_refs, window_refs = ApplicationReferences(), WindowReferences()
        app_id = application_refs.publish(ApplicationEntry(session, "maps", "Maps", True))
        directory = {
            "session": session, "application": "maps",
            "surfaces": [
                {"window": window, "surface": f"surface:{window}", "instance": f"instance:{window}", "nativeWindow": True}
                for window in order
            ],
        }
        refs = window_refs.register_directory(directory, "Maps", identity_only=True)
        entries = tuple(SimpleNamespace(app_id=app_id, window_ref=int(ref), title=window, app_is_foreground=False)
                        for ref, window in refs.items())
        controller = SimpleNamespace(interfaces=SimpleNamespace(references=application_refs, windows=window_refs),
                                     transport=SimpleNamespace(session=session))
        return SimpleNamespace(_controller=controller), entries

    _, before = catalogue("listing", ("Maps route", "Another route"))
    computer, current = catalogue("current", ("Another route", "Maps route"))
    assert (before[0].app_id, before[0].window_ref) == (current[0].app_id, current[0].window_ref)
    assert current[0].title != before[0].title
    with pytest.raises(RuntimeError, match="References are local"):
        find_window(current, None)
    found = find_window(current, before[0].title)
    assert found.window_ref != before[0].window_ref
    assert observed_binding(computer, found) == {
        "session": "current", "rootWindow": "Maps route", "surface": "surface:Maps route",
        "instance": "instance:Maps route",
    }


@pytest.mark.parametrize("reason", ["foreground_has_no_regular_window", "preexisting_system_window"])
def test_background_gate_preserves_the_foreground_observer_startup_failure(tmp_path, reason):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    monitor = run_path(str(harness))["DesktopMonitor"](tmp_path)
    error = {
        "event": "error",
        "reason": reason,
        "detail": "The foreground process has no visible regular window",
        "pid": 721,
        "application": "com.apple.UserNotificationCenter",
    }
    (tmp_path / "windows.jsonl").write_text(json.dumps(error) + "\n", encoding="utf-8")
    assert monitor.finish() == {
        "status": "inconclusive",
        "detail": error["detail"],
        "startup_error": error,
    }


@pytest.mark.parametrize("disturbance", ["system-panel", "window-raised", "activation", "foreground-sample", "focus"])
@pytest.mark.parametrize("disturbance_at", ["before-info", "before-publish"])
def test_maps_gate_stops_before_next_write_after_confirmed_interference(monkeypatch, tmp_path, disturbance, disturbance_at):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    workflow = run_path(str(harness))
    run = workflow["run"]
    output = tmp_path / "evidence"
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    (vault / "original.canvas").write_text('{"nodes": [], "edges": []}')
    monitor = workflow["DesktopMonitor"](output)
    initial = {
        "pid": 10, "guardPresent": True, "overlapAbove": [], "overlappingTargetPids": [20],
        "overlappingTargetWindowIDs": [201, 202], "clipboard": 3,
    }
    windows = [{"event": "start", "pid": 10, "clipboard": 3}, {"event": "state", "state": initial}]
    focus = [{"event": "start", "known": True}, {"event": "focus", "state": "stable"}]

    def write_samples():
        (output / "windows.jsonl").write_text("".join(json.dumps(row) + "\n" for row in windows))
        (output / "focus.jsonl").write_text("".join(json.dumps(row) + "\n" for row in focus))

    def sample_interference():
        state = {
            "system-panel": {"systemWindowIDs": [8853]},
            "window-raised": {"overlapAbove": [201]},
            "foreground-sample": {"pid": 21},
        }.get(disturbance)
        if state is not None:
            windows.extend([
                {"event": "state", "state": {**initial, **state}},
                {"event": "state", "state": initial},
            ])
        elif disturbance == "activation":
            windows.extend([{"event": "activation", "pid": 21}, {"event": "activation", "pid": initial["pid"]}])
        else:
            focus.extend([{"event": "focus", "state": "changed"}, {"event": "focus", "state": "stable"}])
        write_samples()

    monitor.start = write_samples
    monitor.finish = lambda _ids: monitor.summary(
        [*windows, {"event": "end", "samples": 3, "cursorMovedSamples": 0}],
        [*focus, {"event": "end", "samples": 3, "known": 3, "confirmedChangedSamples": int(disturbance == "focus")}],
        (201, 202),
    )

    class ComputerStub:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            pass

        def list_windows(self, *, app_name):
            return SimpleNamespace(windows=(SimpleNamespace(
                title=app_name, app_id=1, window_ref=2, app_is_foreground=False,
            ),))

        def app(self, _app_id):
            return object()

    info_click = Mock(return_value=["route details"])
    save_attachment = Mock(return_value=(vault / "unsafe.png", "digest"))
    make_board = Mock(side_effect=AssertionError("Confirmed interference must stop board creation"))

    def find_route(_maps):
        if disturbance_at == "before-info":
            sample_interference()
        return SimpleNamespace(screenshot=b"image")

    def open_details(maps, _frame, _pixel):
        details = maps.journal.perform("maps-info", info_click)
        if disturbance_at == "before-publish":
            sample_interference()
        return details

    replacements = {
        "Computer": lambda **_kwargs: ComputerStub(),
        "DesktopMonitor": lambda _output: monitor,
        "observed_binding": lambda _computer, _choice: dict.fromkeys(workflow["WINDOW_BINDING_FIELDS"], "binding"),
        "runtime_snapshot": lambda _root: {"driver": {}},
        "verified_driver": lambda *_args: {},
        "read_engine_snapshot": dict,
        "find_route": find_route,
        "open_details": open_details,
        "save_attachment": save_attachment,
        "make_board": make_board,
        "set_diagnostic_handler": lambda _handler: None,
    }
    for name, replacement in replacements.items():
        monkeypatch.setitem(run.__globals__, name, replacement)
    result = run(SimpleNamespace(
        vault=vault, title="new-board", existing_board=None, switch_away="original", output=output,
        maps_name="Maps", maps_title="Maps", obsidian_title="Obsidian", maps_ref=None, obsidian_ref=None,
        details_from_print_preview=False, detail_pixel=None,
    ))

    assert info_click.call_count == int(disturbance_at == "before-publish")
    save_attachment.assert_not_called()
    make_board.assert_not_called()
    assert result["passed"] is False
    expected_error = {
        "system-panel": "system permission window",
        "window-raised": "target window rose above",
        "activation": "foreground changed",
        "foreground-sample": "foreground changed",
        "focus": "original focus changed",
    }
    assert expected_error[disturbance] in result["error"]
    assert result["desktop"]["status"] == "interference"
    assert result["desktop"]["system_window_ids"] == ([8853] if disturbance == "system-panel" else [])


@pytest.mark.parametrize("case", ["unique", "duplicate-frame", "physical-window-moved", "binding-changed"])
def test_background_gate_joins_a_physical_maps_wid_to_one_scoped_choice(monkeypatch, case):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    find_maps_window = run_path(str(harness))["find_maps_window"]
    title = "连接问题。"
    earlier, expected = (
        SimpleNamespace(app_id=0, window_ref=ref, title=title, app_is_foreground=False)
        for ref in (0, 1)
    )
    app = Mock(spec=App)
    app.read.side_effect = lambda *, window, **_: SimpleNamespace(
        text=f"{window} standard window {title}", screenshot=None, preparation=None
    )
    computer = SimpleNamespace(app=lambda _app_id: app)
    frames = {0: (270, 199, 1024, 768), 1: (439, 199, 1024, 768)}
    monkeypatch.setitem(find_maps_window.__globals__, "bounds", lambda _observation, ref:
                        dict(zip(("x", "y", "width", "height"), frames[ref], strict=True)))
    capture_identity = Mock(side_effect=[(30378, 12.0, frames[1]), (30378, 12.0, frames[1])])
    identity = Mock(side_effect=[0, 5 if case == "binding-changed" else 0, 1, 1])
    monkeypatch.setitem(find_maps_window.__globals__, "observed_binding", identity)
    if case == "duplicate-frame":
        frames[0] = frames[1]
    elif case == "physical-window-moved":
        capture_identity.side_effect = [(30378, 12.0, frames[1]), (30378, 12.0, frames[0])]
    if case == "unique":
        assert find_maps_window(computer, (earlier, expected), title, capture_identity) is expected
        assert [call.kwargs for call in app.read.mock_calls] == [
            {"view": "tree", "full": True, "window": ref, "allow_foreground": False} for ref in (0, 1)
        ]
    else:
        with pytest.raises(RuntimeError, match="one current SDK window|stable original SDK window root"):
            find_maps_window(computer, (earlier, expected), title, capture_identity)


@pytest.mark.parametrize("bus", ["公交车1分钟后开出", "05:13到达"])
def test_maps_selects_the_observed_metro_candidate_before_capturing_the_overview(monkeypatch, bus):
    workflow = run_path(str(Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"))
    find_route = workflow["find_route"]
    text = (
        "16 (*) 公共交通, Minimum: 0, Maximum: 0\n"
        "186 文本栏 Placeholder: 起点, Value: 天安门\n"
        "189 文本栏 Placeholder: 终点, Value: 中国国家图书馆\n"
        f"31 text (clickable) 1小时16分钟、{bus} · ¥4\n"
        "29 text (clickable) 44分钟、计划发车间隔：5–10分钟 · ¥4"
    )
    frame = SimpleNamespace(text=text)
    maps = Mock()
    maps.read.side_effect = [SimpleNamespace(text=""), frame]
    maps.until.side_effect = lambda _name, validate, **_kwargs: validate(frame)
    monkeypatch.setitem(find_route.__globals__, "open_directions_for_library", Mock())
    label = "44分钟、计划发车间隔"
    assert find_route(maps, route_label=label) is frame
    assert maps.click.call_count == 1 and maps.click.call_args.args[1].ref == 29
    assert [call[0] for call in maps.method_calls][-2:] == ["click", "read"]
    assert workflow["itinerary_candidate"](frame, label).ref == 29
    assert workflow["itinerary_candidate"](SimpleNamespace(text=text.rsplit("\n", 1)[0]), label) is None
    assert workflow["itinerary_candidate"](SimpleNamespace(text=text + "\n30 44分钟、计划发车间隔 · ¥3"), label) is None


def test_background_gate_reads_only_complete_ordered_visible_route_details(monkeypatch, tmp_path):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    workflow = run_path(str(harness))
    open_details = workflow["open_details"]
    monkeypatch.setitem(open_details.__globals__, "observer_time_ns", count(1).__next__)
    monkeypatch.setitem(open_details.__globals__, "screenshot_point", lambda *_args, **_kwargs: (10, 30))
    app = Mock(spec=App)
    image_target = app.point.return_value
    app.click.return_value = SimpleNamespace(status="dispatched")
    steps = [
        "出发, 中国北京市东城区长安街北侧",
        "步行至天安门东地铁站, 350米，大约8分钟",
        "乘坐1号线八通线地铁, 开往苹果园, 运营时间：05:12 — 23:48, ¥4",
        "在西单下车, 经过天安门西之后",
        "乘坐4号线大兴线地铁, 开往安河桥北, 免费换乘",
        "在国家图书馆下车, 经过动物园之后",
        "步行至目的地, 200米，大约4分钟",
        "到达, 中国北京市海淀区中关村南大街33号(近西直门外大街)",
    ]

    def observe(itinerary):
        lines = "\n".join(f'{index} unknown (clickable) "{step}"' for index, step in enumerate(itinerary, 20))
        return SimpleNamespace(text=f"16 text (clickable) 详细信息, Secondary Actions: 退出\n{lines}")

    class Maps(workflow["TargetWindow"]):
        def until(self, action, check):
            assert action == "maps-route-details"
            assert check(observe(steps[1:-1])) is None
            assert check(observe([*steps[:3], steps[4], steps[3], *steps[5:]])) is None
            current = [
                *steps[:3],
                "在军事博物馆下车, 经过木樨地之后",
                "乘坐9号线地铁, 开往国家图书馆, 免费换乘",
                *steps[5:],
            ]
            assert check(observe(current)) == current
            rendered = observe(current).text.splitlines()
            body = ["        10 container", *["            " + line for line in rendered[1:]]]
            title = ["        11 container", "            " + rendered[0]]
            assert check(SimpleNamespace(text="\n".join(["    9 群组", *body, *title]))) == current
            assert check(SimpleNamespace(text="\n".join(["    8 群组", *body, "    9 群组", *title]))) is None
            assert check(observe([*current[:-3], "在白石桥南下车, 经过白堆子之后", *current[-2:]])) is None
            return check(observe(steps))

    maps = Maps(app, 4, workflow["Journal"](tmp_path))
    assert open_details(maps, SimpleNamespace(text="76 text 45分钟 · ¥4"), None) == steps
    app.point.assert_called_once_with((10, 30), window=4)
    app.click.assert_called_once_with(at=image_target, force_pointer=False)


@pytest.mark.parametrize(
    ("scale", "capture_id", "live_frame", "manual_pixel", "error"),
    [
        (2.0, "overview", (340, 240, 1280, 800), None, None),
        (2.0, "overview", (339.75, 240.25, 1280, 800), None, None),
        (2.0, "overview", (80, -120, 1280, 800), None, "independently confirmed"),
        (1.75, "overview", (340, 240, 1280, 800), None, "native coordinate extent"),
        (2.0, "previous", (340, 240, 1280, 800), None, "original native coordinates"),
        (1.75, "overview", None, (30, 20), None),
    ],
    ids=["translated-scaled", "ax-rounding", "ax-origin-drift", "same-aspect-crop", "previous-capture",
         "explicit-current-pixel"],
)
def test_maps_info_click_validates_automatic_mapping_from_delivered_capture(
    monkeypatch, tmp_path, scale, capture_id, live_frame, manual_pixel, error,
):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    workflow = run_path(str(harness))
    open_details = workflow["open_details"]
    rectangles = {
        1: {"x": 340, "y": 240, "width": 1280, "height": 800},
        76: {"x": 420, "y": 280, "width": 120, "height": 40},
    }
    monkeypatch.setitem(open_details.__globals__, "bounds", lambda _, ref: rectangles[ref])
    png = BytesIO()
    Image.new("RGB", (640, 400)).save(png, format="PNG")
    image = decode_capture({
        "id": "overview", "kind": "window", "scope": "maps-surface", "startedAt": 1, "completedAt": 2,
        "width": 640, "height": 400, "png": base64.b64encode(png.getvalue()).decode(),
    }, "window", "maps-surface")
    frame = SimpleNamespace(screenshot=image, text="1 standard window 地图\n    76 text 45分钟 · ¥4")
    journal = workflow["Journal"](tmp_path)
    journal.delivered_captures["maps-overview-image"] = {
        "capture": capture_id,
        "windowID": 100,
        "coordinates": {
            "space": "window-pixels", "origin": "top-left", "nativeSpace": "screen-points",
            "toNative": (scale, 0.0, 0.0, scale, 80.0, -120.0),
        },
    }
    maps = SimpleNamespace(
        journal=journal, click_image=Mock(), until=Mock(return_value=["verified route"]),
        live_window_frame=Mock(return_value=live_frame),
    )
    if error:
        with pytest.raises(RuntimeError, match=error):
            open_details(maps, frame, manual_pixel)
        maps.click_image.assert_not_called()
        maps.until.assert_not_called()
    else:
        assert open_details(maps, frame, manual_pixel) == ["verified route"]
        maps.click_image.assert_called_once_with("maps-open-detail-hotspot", manual_pixel or (84, 30))
    if manual_pixel is not None or capture_id != "overview":
        maps.live_window_frame.assert_not_called()
    else:
        maps.live_window_frame.assert_called_once_with(100)


def test_obsidian_switcher_counts_selectable_results_with_their_highlighted_titles(monkeypatch):
    monkeypatch.delattr("time.CLOCK_MONOTONIC_RAW", raising=False)
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    workflow = run_path(str(harness))
    prompt = workflow["FILE_PROMPT"]
    stem = "P222 Away 2ca62241cc"
    field = f"    1241 文本栏 (text-input, reports focus) Placeholder: {prompt}…, Value: {stem}"
    option = '    1243 container (clickable) "P222,  , Away, 2ca62241cc, .canvas", Value: ""'
    title = '        1261 container P222   Away   2ca62241cc .canvas, Value: ""'

    def choose(*lines):
        tree = workflow["rows"]("\n".join([field, *lines]))
        selected = workflow["chooser_candidate"](tree, tree[0], prompt, stem + ".canvas")
        return selected.ref if selected else None

    assert choose(option, title) == 1243
    assert choose(option, title, option.replace("1243", "1244"), title.replace("1261", "1262")) is None
    assert choose(option, title.replace("Away   2", "Away    2")) is None
    assert choose(option, title.replace(".canvas", ".md")) is None
    assert choose(option, "    " + title) is None
    assert choose(option, '    1250 container', title) is None
    assert choose("2 container", option, title) is None

    exact = f'    1243 container (clickable) "{stem}.canvas", Value: ""'
    assert choose(exact, f"        1261 container {stem}.canvas") == 1243
    assert choose('    1242 container (clickable) Another.canvas', exact) is None
    assert choose(f'    1244 button "{stem}.canvas"') == 1244
    assert choose(f"    1244 list item (clickable) {stem}.canvas") == 1244


def test_background_gate_stops_before_filtering_duplicate_media_pickers(tmp_path):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    import_media = run_path(str(harness))["import_and_reopen"]
    board = tmp_path / "route.canvas"
    board.touch()
    button = SimpleNamespace(
        text=f"1 standard window route - {tmp_path.name} - Obsidian\n"
        "99 container (clickable) 添加媒体文件（点击或拖动）"
    )
    duplicate = SimpleNamespace(
        text="	969 文本栏 (text-input) Placeholder: 搜索…, Value: \"\"\n"
        "	975 文本栏 (text-input, reports focus) Placeholder: 搜索…, Value: \"\""
    )
    attempted = []

    class Obsidian:
        def read(self, _):
            return button

        def click(self, _, row):
            attempted.append(row.ref)

        def action(self, *_):
            pytest.fail("The acceptance flow must exercise ordinary click on the media button")

        def until(self, _, check):
            return check(duplicate)

        def paste(self, *_):
            pytest.fail("The harness tried to filter while two media pickers were open")

    with pytest.raises(RuntimeError, match="did not open exactly one focused picker"):
        import_media(Obsidian(), tmp_path, board, tmp_path / "map.png", "other")
    assert attempted == [99]


@pytest.mark.parametrize(("reopened_title", "visual", "render_status", "resize_at"), [
    ("route", "expected", "pass", None),
    ("route", "previous-route", "mismatch", None),
    ("route", "placeholder", "mismatch", None),
    ("route", "unbound", "inconclusive", None),
    ("route", "composed-clear", "pass", None),
    ("route", "composed-covered", "inconclusive", None),
    ("route", "composed-previous-route", "mismatch", None),
    ("other", "expected", None, None),
    ("route", "expected", "pass", "away"),
    ("route", "expected", None, "reopen"),
])
def test_background_gate_requires_attachment_on_the_exact_reopened_canvas(
    tmp_path, monkeypatch, reopened_title, visual, render_status, resize_at,
):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    import_media = run_path(str(harness))["import_and_reopen"]
    board = tmp_path / "route.canvas"
    board.touch()
    attachment = tmp_path / "map.png"
    node = {"id": "map", "type": "file", "file": attachment.name, "width": 400, "height": 300}
    map_image = Image.new("RGB", (320, 240), "#203345")
    draw = ImageDraw.Draw(map_image)
    draw.rectangle((0, 0, 122, 239), fill="#14212d")
    draw.rectangle((12, 62, 110, 118), fill="#409dff")
    draw.line([(150, 190), (230, 135), (275, 45)], width=10, fill="#8bb34b")
    map_image.save(attachment)
    screenshot = Image.new("RGB", (500, 400), "#292929")
    if visual != "placeholder":
        shown = map_image.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if visual.endswith("previous-route") else map_image
        screenshot.paste(shown.resize((160, 120)), (160, 124))
    composed = {}
    if visual.startswith("composed-"):
        sheet = Image.new("RGB", (470, 370), "black")
        sheet.paste(screenshot.resize((400, 320)), (32, 16))
        # A later small piece can cover the outer region while leaving good image correlation.
        # The ownership proof must still reject the overlapping pixel crop.
        child = (170, 120, 20, 14) if visual == "composed-covered" else (40, 30, 20, 14)
        x, y, w, h = child
        sheet.paste("#777777", (x, y, x + w, y + h))
        screenshot = sheet
        composed = {"root_piece": (32, 16, 400, 320), "native_pixels": (500, 400), "covering_pieces": [child]}
    buffer = BytesIO()
    screenshot.save(buffer, format="PNG")
    screenshot_bytes = buffer.getvalue()
    initial = SimpleNamespace(
        text=f"1 standard window route - {tmp_path.name} - Obsidian\n"
        "99 container (clickable) 添加媒体文件（点击或拖动）"
    )
    reopened = SimpleNamespace(
        text=f"1 standard window {reopened_title} - {tmp_path.name} - Obsidian\n"
        f"\t99 container (clickable) /{attachment.name}?version=1",
        screenshot=screenshot_bytes,
    )
    frames = {1: (30, 100, 250, 200), 99: (110, 162, 80, 60)}

    def details(*, element, **_kwargs):
        rectangle = dict(zip(("x", "y", "width", "height"), frames[element], strict=True))
        rectangle.update(valid=True, space="macos:screen")
        return SimpleNamespace(text='"geometry.bounds": ' + json.dumps(rectangle))

    reopened.read_details = details
    picker = SimpleNamespace(
        text='969 文本栏 (text-input, reports focus) Placeholder: 搜索…, Value: ""'
    )

    def write_node(height):
        board.write_text(json.dumps({"nodes": [{**node, "height": height}], "edges": []}), encoding="utf-8")

    def save(*_):
        write_node(400 if resize_at else 300)

    def select(_window, _vault, _title, label, *, before_submit=None):
        if label == resize_at:
            write_node(300)
        if before_submit is not None:
            before_submit()

    selected = Mock(side_effect=select)
    monkeypatch.setitem(import_media.__globals__, "select_board", selected)
    monkeypatch.setitem(import_media.__globals__, "choose_named_result", save)
    obsidian = Mock()
    obsidian.journal = SimpleNamespace(delivered_captures={
        "obsidian-reopened-image": {
            "capture": "same-capture", "windowID": 201, "sha256": sha256(screenshot_bytes).hexdigest(),
            "coordinates": {
                "space": "window-pixels", "origin": "top-left", "nativeSpace": "screen-points",
                "toNative": (0.5, 0, 0, 0.5, 30, 100),
            },
            **composed,
        },
    } if visual != "unbound" else {})
    obsidian.read.side_effect = [initial, reopened]
    obsidian.until.side_effect = lambda label, check: check(
        picker if label == "obsidian-media-picker-opened" else SimpleNamespace(text="")
    )
    if resize_at == "reopen":
        with pytest.raises(RuntimeError, match="File node did not persist unchanged through reopen"):
            import_media(obsidian, tmp_path, board, attachment, "other")
    elif reopened_title == "route":
        assert import_media(obsidian, tmp_path, board, attachment, "other") == node
        render = obsidian.journal.reopened_attachment_render
        assert render["status"] == render_status
        if render_status == "pass":
            assert render["pixel_rect"] == ((160, 115, 288, 211) if composed else (160, 124, 320, 244))
            assert render["capture"] == "same-capture"
        if visual == "composed-covered":
            assert "covers" in render["reason"]
    else:
        with pytest.raises(RuntimeError, match="The delivered reopened image did not show the target canvas"):
            import_media(obsidian, tmp_path, board, attachment, "other")
    assert [call.args[-2:] for call in selected.call_args_list] == [("other", "away"), ("route", "reopen")]
    obsidian.read.assert_called_with("obsidian-reopened-image", view="both")


def test_background_gate_verifies_the_attachment_and_preserves_the_existing_canvas(tmp_path):
    harness = Path(__file__).resolve().parents[2] / "manual/maps_obsidian_background_workflow.py"
    verify = run_path(str(harness))["added_attachment"]
    attachment = tmp_path / "route.png"
    note = {"id": "note", "type": "text", "text": "原有卡片", "x": 10, "y": 20, "width": 250, "height": 60}
    other = {"id": "other", "type": "text", "text": "行程", "x": 280, "y": 20, "width": 250, "height": 60}
    edge = {"id": "edge", "fromNode": "note", "fromSide": "right", "toNode": "other", "toSide": "left"}
    image = {"id": "image", "type": "file", "file": attachment.name, "width": 400, "height": 300}
    before = {"nodes": [note, other], "edges": [edge]}
    assert verify(before, {"nodes": [image, other, note], "edges": [edge]}, tmp_path, attachment) == image
    assert verify(before, before, tmp_path, attachment) is None
    with pytest.raises(RuntimeError, match="existing canvas"):
        verify(before, {"nodes": [note, other, image], "edges": []}, tmp_path, attachment)
    with pytest.raises(RuntimeError, match="existing canvas"):
        verify(before, {"nodes": [{**note, "width": 400}, other, image], "edges": [edge]}, tmp_path, attachment)
    with pytest.raises(RuntimeError, match="multiple file nodes"):
        verify(
            before, {"nodes": [note, other, image, {**image, "id": "copied"}], "edges": [edge]}, tmp_path, attachment
        )


def test_background_selection_has_no_agent_arguments():
    expected = {
        Computer: "(*, allow_global_input=True, input_mode='default', app_provider=None)",
        App.read: "(self, *, view='tree', full=False, menu_path=None, allow_foreground=None, window=None, visual='never')",
        App.click: "(self, options=None, *, at, window=None, force_pointer=False, observe=True)",
        App.paste: "(self, text, *, window=None)",
        Element.paste: "(self, text)",
        Computer.paste: "(self, text)",
    }
    assert {method: str(signature(method)) for method in expected} == expected


def test_existing_mcp_tool_schemas():
    tools = asyncio.run(ComputerUseServer().server.request_handlers[ListToolsRequest](ListToolsRequest())).root.tools
    assert [tool.name for tool in tools] == ["computer_use", "computer_use_reset"]
    use, reset = (tool.inputSchema for tool in tools)
    assert set(use["properties"]) == {"title", "code"}
    assert use["required"] == ["code"]
    assert use["additionalProperties"] is False
    assert use["properties"]["code"]["maxLength"] == 65536
    assert reset == {"type": "object", "properties": {}, "additionalProperties": False}


@pytest.mark.parametrize("key_spelling", ["super+shift+g", "cmd+shift+g"])
def test_read_and_input_keep_original_intents(key_spelling):
    result = SimpleNamespace(screenshot=bytearray(b"captured image"))
    controller = SimpleNamespace(transport=SimpleNamespace(platform="macos"), run=AsyncMock(return_value=result))

    def handle(cls):
        value = object.__new__(cls)
        value._executor = SimpleNamespace(run=lambda call: asyncio.run(call()))
        value._controller = controller
        return value

    computer, app, element = (handle(cls) for cls in (Computer, App, Element))
    app._window_title = None
    element._owner = app
    element._snapshot = {"reference": 1}
    text = "/tmp/route-overview.png"

    assert app.read(view="image", window=4) is result
    assert app.read(view="image", window=4) is result
    assert app.paste(text, window=5) is result
    assert app.press_key(key_spelling, window=5) is result
    with pytest.raises(ComputerUseError, match="unsupported key or modifiers"):
        app.press_key("cmd+super+g", window=5)
    controller.transport.platform = "windows"
    with pytest.raises(ComputerUseError, match="unsupported key or modifiers"):
        app.press_key("cmd+shift+g", window=5)
    controller.transport.platform = "macos"
    assert element.paste(text) is result
    assert app.click(at=(2, 3), window=4) is result
    assert app.click(at=(2, 3), window=4, force_pointer=True) is result
    assert computer.paste(text) is result

    read, reread, paste, key, element_paste, ordinary_click, forced_click, global_paste = (
        call.args[0] for call in controller.run.await_args_list
    )
    assert read == reread == ObserveUI(app, "image", False, None, allow_foreground=None, window=4)
    assert paste == UIKeyboard(app, "paste", {"text": text}, 5)
    assert key == UIKeyboard(app, "press_key", {"key": "super+shift+g"}, 5)
    assert element_paste == ActOnElement(app, element._snapshot, "paste", {"text": text})
    assert isinstance(ordinary_click, UIPointer) and "pointerOnly" not in ordinary_click.options
    assert isinstance(forced_click, UIPointer) and forced_click.options["pointerOnly"] is True
    assert isinstance(global_paste, ComputerInput)
    assert global_paste.intent.global_input is True and global_paste.intent.parameters == {"text": text}
    assert app.read(view="image", window=4, allow_foreground=False) is result
    assert controller.run.await_args.args[0] == ObserveUI(app, "image", False, None, allow_foreground=False, window=4)
    controller.run.reset_mock()
    for handle in (app, element, computer):
        with pytest.raises(ComputerUseError) as caught:
            handle.paste(result.screenshot)
        assert (caught.value.code, caught.value.effect) == ("invalid_request", "none")
    controller.run.assert_not_awaited()
