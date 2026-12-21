# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An enumerated address bar is not evidence about the page below it."""

import json
from types import SimpleNamespace

import pytest
from computer_use.identity import Record
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.views.publication import tree_document
from computer_use.native.contracts import Binding
from computer_use.session.observation import lazy_observation
from computer_use_mcp.output import ObservationPresenter

from regression.test_migrated_read_projection import ax_field, macos_node
from regression.test_migrated_read_provider_facts import observation


def _frame(engine, has_page):
    raw = observation("macos")
    window = macos_node("root", "AXWindow", "Shipment", children=["host"])
    window["properties"].append(ax_field("AXDocument", "https://example.test/orders"))
    host = macos_node("host", "AXGroup", "Shipment", children=["bar", "page"] if has_page else ["bar"])
    host["properties"].append(ax_field("AXURL", "https://example.test/orders"))
    raw["nodes"] = [
        window,
        host,
        macos_node("bar", "AXToolbar", "", children=["back", "next", "address"]),
        macos_node("back", "AXButton", "Return to previous page"),
        macos_node("next", "AXButton", "Continue forward"),
        macos_node("address", "AXTextField", "Address or search"),
    ]
    if has_page:
        raw["nodes"].extend(
            [
                macos_node("page", "AXWebArea", "Orders", children=["dest"]),
                macos_node("dest", "AXTextField", "Destination"),
            ]
        )
    data = json.dumps(raw).encode()
    capture = engine.open_read_frame("json", data, len(data)).capture("window", [])
    return NativeSnapshot.number(capture, {key: str(i) for i, key in enumerate(capture.source_tokens)})


@pytest.mark.parametrize("has_page", [False, True])
def test_window_with_only_a_web_host_supplements_without_rejecting_its_controls(native_read, has_page):
    snapshot = _frame(native_read, has_page)
    assert snapshot.capture.visual_text_needed() is not has_page
    assert not snapshot.capture.window_content_unexposed()
    controller = SimpleNamespace(transport=SimpleNamespace(capabilities=()))
    document = tree_document(
        controller, Binding("session", "host", "window", "surface"), snapshot, prepared=prepare_snapshot(snapshot)
    )
    presenter = ObservationPresenter()
    try:
        text = presenter.text(
            {
                "source": Record(),
                "scope": "surface",
                "view": "window",
                "state": lazy_observation(document, None),
                "document": document,
                "refs": dict(snapshot.refs),
                "full": False,
                "publicApi": True,
            }
        )
        assert "Address or search" in text
        assert ("Destination" in text) is has_page
        assert ("No web area" in text) is not has_page
    finally:
        presenter.close()
