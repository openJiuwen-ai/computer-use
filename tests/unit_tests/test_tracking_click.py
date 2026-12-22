# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A label before the button or a remounted row must not redirect a conditional click."""

import asyncio
from types import SimpleNamespace

import pytest
from computer_use import App
from computer_use.session import events
from computer_use.visual.tracking import wait as waiting


def _frame(number, *, name="A12", button_ref="26", enabled=True, scope="jobs", other="A13"):
    nodes = {
        "window": {"role": "window", "children": ["a", "b"]},
        "a": {"role": "row", "children": ["title", "button"]},
        "title": {"role": "static_text", "name": name},
        "button": {"role": "button", "name": "Preview", "states": {"enabled": enabled}},
        "b": {"role": "row", "children": ["title2", "button2"]},
        "title2": {"role": "static_text", "name": other},
        "button2": {"role": "button", "name": "Preview", "states": {"enabled": True}},
    }
    capture = SimpleNamespace(id=str(number), roots=("window",), node_view=nodes.get, collection_issues=list)
    aliases = {"title": "22", "button": button_ref, "title2": "11", "button2": "12"}
    snapshot = SimpleNamespace(capture=capture, source_tokens=tuple(nodes), aliases=aliases)
    part = SimpleNamespace(prepared=SimpleNamespace(snapshot=snapshot), scope=(scope, 1))
    return SimpleNamespace(parts=[part], screenshot=None)


class _App:
    _bound_app = None
    _controller = None
    _executor = SimpleNamespace(run=lambda f: asyncio.run(f()))

    def __init__(self, frames, *, fail=False):
        self.frames = iter(frames)
        self.selected = []
        self.clicks = 0
        self.fail = fail
        self.receipt = object()

    async def _read(self, *, view, full, window):
        assert (view, full, window) == ("tree", True, 0)
        frame = next(self.frames)
        events.explicit_observation_completed({"state": frame, "view": "window"})
        return frame

    def element(self, ref, *, window):
        self.selected.append((ref, window))
        return self

    def click(self):
        self.clicks += 1
        if self.fail:
            raise RuntimeError("dispatch uncertain")
        return self.receipt


@pytest.fixture
def deliveries(monkeypatch):
    entries = []
    monkeypatch.setattr(events, "_observation_handler", entries.append)
    monkeypatch.setattr(waiting, "observation_document", lambda frame: frame)
    ticks = iter(range(0, 30000, 125))
    monkeypatch.setattr(waiting, "_now_ms", lambda: next(ticks))
    return entries


def _click(app):
    return App.click_when_ready(app, labels=["A12"], button="Preview", window=0)


def test_click_only_fresh_button_alias_never_label_or_old_ref(deliveries):
    fresh = _frame(4, button_ref="39")
    app = _App([_frame(1, enabled=False), _frame(2), _frame(3), fresh])
    assert _click(app) is app.receipt
    assert app.selected == [(39, 0)]
    assert app.clicks == 1
    assert [item["observation"]["state"] for item in deliveries] == [fresh]


@pytest.mark.parametrize("fresh", [
    _frame(3, name="A14"), _frame(3, other="A12"), _frame(3, enabled=False),
    _frame(3, scope="different"), _frame(2), _frame(3, button_ref=None),
])
def test_recheck_failure_stops_before_input(deliveries, fresh):
    app = _App([_frame(1), _frame(2), fresh])
    with pytest.raises(ValueError):
        _click(app)
    assert not app.selected and not deliveries


def test_no_retry_after_uncertain_dispatch(deliveries):
    app = _App([_frame(1), _frame(2), _frame(3)], fail=True)
    with pytest.raises(RuntimeError, match="dispatch uncertain"):
        _click(app)
    assert app.clicks == 1


def _group(number, *, role="container", field_y=917, button_y=915):
    frame = _frame(number)
    snapshot = frame.parts[0].prepared.snapshot
    nodes = {ref: snapshot.capture.node_view(ref) for ref in snapshot.source_tokens}
    nodes["window"]["children"] = ["a"]
    nodes["a"].update(role=role, children=["title", "region", "period", "title2", "button"])
    nodes["region"] = {"role": "static_text", "name": "West"}
    nodes["period"] = {"role": "static_text", "name": "Spring"}
    for ref, x, y in (("title", 109, field_y), ("region", 230, 917), ("period", 341, 917),
                      ("title2", 109, 985), ("button", 693, button_y)):
        if y is not None:
            bounds = {"space": "screen", "x": x, "y": y, "width": 99, "height": 28}
            nodes[ref]["geometry"] = {"bounds": bounds}
    snapshot.capture.node_view = nodes.get
    snapshot.source_tokens = tuple(nodes)
    return frame


def _click_group(app):
    return App.click_when_ready(app, labels=["A12", "West", "Spring"], button="Preview", window=0)


@pytest.mark.parametrize("role", ["group", "container"])
def test_click_aligned_fields_in_group(deliveries, role):
    app = _App([_group(i, role=role) for i in (1, 2, 3)])
    assert _click_group(app) is app.receipt
    assert app.selected == [(26, 0)]


@pytest.mark.parametrize("fresh", [
    _group(3, field_y=985), _group(3, button_y=985),
    _group(3, field_y=None), _group(3, button_y=None),
])
def test_flat_group_rejects_other_row_or_unconfirmed_geometry(deliveries, fresh):
    app = _App([_group(1), _group(2), fresh])
    with pytest.raises(ValueError, match="row"):
        _click_group(app)
    assert not app.selected and not deliveries


def test_button_content_is_not_a_row_identifier(deliveries):
    fresh = _frame(3)
    snapshot = fresh.parts[0].prepared.snapshot
    nodes = {ref: snapshot.capture.node_view(ref) for ref in snapshot.source_tokens}
    nodes["a"]["children"] = ["details", "button"]
    nodes["details"] = {"role": "button", "name": "Details", "children": ["title"]}
    snapshot.source_tokens = tuple(nodes)
    snapshot.capture.node_view = nodes.get
    app = _App([_frame(1), _frame(2), fresh])
    with pytest.raises(ValueError, match="missing_labels"):
        _click(app)
    assert not app.selected and not deliveries


def test_multiple_scopes_do_not_default_to_first_window(deliveries):
    fresh = _frame(3)
    fresh.parts += _frame(3, scope="second", button_ref="61").parts
    app = _App([_frame(1), _frame(2), fresh])
    with pytest.raises(ValueError, match="Multiple scopes"):
        _click(app)
    assert not app.selected and not deliveries


def test_button_name_does_not_substitute_for_unrelated_record_text(deliveries):
    app = _App([_frame(1)])
    with pytest.raises(ValueError, match="standalone"):
        App.click_when_ready(app, labels=["Heading", "Preview"], button="Preview", window=0)
    assert app.clicks == 0 and not deliveries
