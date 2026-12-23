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


class _App(App):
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


def _with_sharing_control(number, *, signature=True, focused="owner", **changes):
    frame = _frame(number)
    owner = {"window": "owner", "instance": "a", "surface": "main", "node": "window", "kind": "window"}
    child = {
        "window": "child", "instance": "b", "surface": "aux", "node": "dialog", "kind": "dialog",
        "parentState": "known", "parent": "owner", "modal": False, **changes,
    }
    directory = {"session": "s", "focusedWindow": focused, "surfaces": (owner, child), "rootDiscoveryComplete": True}
    header = SimpleNamespace(directory=directory, directory_gaps=())
    frame.parts[0].scope = ("s", "a", "owner", "main", "window")
    capture = frame.parts[0].prepared.snapshot.capture
    capture.session, capture.surface = "s", "main"
    companion = SimpleNamespace(
        session="s", surface="aux", roots=("dialog",), collection_issues=list,
        sharing_control_signature=lambda root: (root, "button") if signature else None,
    )
    prepared = SimpleNamespace(snapshot=SimpleNamespace(capture=companion))
    frame.parts.insert(0, SimpleNamespace(kind="interface_header", values=(header,)))
    frame.parts.append(SimpleNamespace(prepared=prepared, scope=("s", "b", "child", "aux", "dialog")))
    return frame


def test_verified_sharing_control_does_not_block_click(deliveries):
    app = _App([_with_sharing_control(i) for i in range(3)])
    assert _click(app) is app.receipt
    assert app.selected == [(26, 0)]


@pytest.mark.parametrize("changes", [
    {"signature": False}, {"focused": "child"}, {"focused": None}, {"modal": True}, {"parent": "other"},
    {"parentState": "unknown"}, {"surface": "replaced"}, {"instance": "new"}, {"node": None}, {"kind": "sheet"},
])
def test_recheck_rejects_unverified_companion(deliveries, changes):
    app = _App([_with_sharing_control(1), _with_sharing_control(2), _with_sharing_control(3, **changes)])
    with pytest.raises(ValueError, match="Multiple scopes"):
        _click(app)
    assert not app.selected and not deliveries


@pytest.mark.parametrize("overrides", [
    {"session": "another"}, {"roots": ("dialog", "second")}, {"collection_issues": lambda: [("partial", None)]},
])
def test_incomplete_or_unrelated_capture_does_not_qualify_as_a_sharing_control(deliveries, overrides):
    frame = _with_sharing_control(1)
    capture = frame.parts[-1].prepared.snapshot.capture
    vars(capture).update(overrides)
    app = _App([frame])
    with pytest.raises(ValueError, match="Multiple scopes"):
        _click(app)
    assert not app.selected and not deliveries


def test_button_name_does_not_substitute_for_unrelated_record_text(deliveries):
    app = _App([_frame(1)])
    with pytest.raises(ValueError, match="standalone"):
        App.click_when_ready(app, labels=["Heading", "Preview"], button="Preview", window=0)
    assert app.clicks == 0 and not deliveries


def _wrapped(number, *, role="row", disabled=False):
    frame = _frame(number)
    snapshot = frame.parts[0].prepared.snapshot
    nodes = {ref: snapshot.capture.node_view(ref) for ref in snapshot.source_tokens}
    nodes["a"].update(role=role, children=["title", "wrap"])
    nodes["wrap"] = {"role": "container", "children": ["controls"], "enabled": not disabled}
    nodes["controls"] = {"role": "group", "children": ["button"]}
    snapshot.capture.node_view = nodes.get
    snapshot.source_tokens = tuple(nodes)
    return frame


@pytest.mark.parametrize("role", ["row", "list_item", "tree_item"])
def test_click_follows_nested_controls_and_inherited_disabled_state(deliveries, role):
    frames = [_wrapped(1, role=role, disabled=True), *[_wrapped(i, role=role) for i in (2, 3, 4)]]
    app = _App(frames)
    assert _click(app) is app.receipt
    assert app.selected == [(26, 0)]
    assert [item["observation"]["state"] for item in deliveries] == [frames[-1]]


def test_nested_record_keeps_its_own_button(deliveries):
    fresh = _wrapped(3, role="row")
    capture = fresh.parts[0].prepared.snapshot.capture
    capture.node_view("wrap")["role"] = "list_item"
    app = _App([_frame(1), _frame(2), fresh])
    with pytest.raises(ValueError, match="missing_child"):
        _click(app)
    assert not app.selected and not deliveries


def _linked_entry(number, *, y=917, nested_key="", link_name="A12"):
    frame = _group(number, button_y=y)
    snapshot = frame.parts[0].prepared.snapshot
    nodes = {ref: snapshot.capture.node_view(ref) for ref in snapshot.source_tokens}
    nodes["a"]["children"] = ["title", "controls"]
    nodes["title"].update(role="link", name=link_name)
    nodes["controls"] = {"role": "group", "children": ["button"], "key": nested_key}
    nodes["toolbar"] = {"role": "group", "children": [{"role": "button", "name": s} for s in ("Back", "Next")]}
    nodes["window"]["children"].append("toolbar")
    snapshot.capture.node_view = nodes.get
    snapshot.source_tokens = tuple(nodes)
    return frame


def test_named_link_can_identify_a_separate_aligned_button_in_a_layout_wrapper(deliveries):
    app = _App([_linked_entry(i) for i in (1, 2, 3)])
    assert _click(app) is app.receipt
    assert app.selected == [(26, 0)]


@pytest.mark.parametrize("changes", [{"y": 1010}, {"nested_key": "A13"}, {"link_name": "A13"}])
def test_nested_button_cannot_cross_a_row_or_reuse_an_old_link(deliveries, changes):
    app = _App([_frame(1), _frame(2), _linked_entry(3, **changes)])
    with pytest.raises(ValueError, match="share a row|missing_child|missing_labels"):
        _click(app)
    assert not app.selected


@pytest.mark.parametrize("identity", [{"name": "A13"}, {"identifier": "A13"}, {}])
def test_semantic_row_does_not_borrow_a_button_from_a_nested_record(deliveries, identity):
    fresh = _wrapped(3)
    snapshot = fresh.parts[0].prepared.snapshot
    nodes = {ref: snapshot.capture.node_view(ref) for ref in snapshot.source_tokens}
    nodes["wrap"].update(identity)
    if not identity:
        nodes["wrap"]["children"].insert(0, "other")
        nodes["other"] = {"role": "static_text", "name": "A13", "box": (0, 100, 50, 20)}
        nodes["title"]["box"] = (0, 0, 50, 20)
        nodes["button"]["box"] = (100, 100, 50, 20)
        snapshot.source_tokens = tuple(nodes)
        snapshot.capture.node_view = nodes.get
    app = _App([_frame(1), _frame(2), fresh])
    with pytest.raises(ValueError, match="missing_child|share a row"):
        _click(app)
    assert not app.selected


def test_existing_unrelated_action_does_not_cancel_wait_for_new_button(deliveries):
    first = _frame(1)
    first.parts[0].prepared.snapshot.capture.node_view("button")["name"] = "Copy link"
    app = _App([first, _frame(2), _frame(3), _frame(4)])
    assert _click(app) is app.receipt
    assert app.selected == [(26, 0)]


@pytest.mark.parametrize("pause, expected_ref", [(150, 33), (2100, 34)])
def test_slow_active_reads_are_distinct_from_idle_gaps(deliveries, monkeypatch, pause, expected_ref):
    clock = 0
    pauses = iter([pause, 150])

    async def sleep(_seconds):
        nonlocal clock
        clock += next(pauses)

    class SlowReader(_App):
        async def _read(self, **options):
            nonlocal clock
            clock += 3100
            return await super()._read(**options)

    monkeypatch.setattr(waiting, "_now_ms", lambda: clock)
    monkeypatch.setattr(waiting, "asyncio", SimpleNamespace(sleep=sleep))
    app = SlowReader([_frame(i, button_ref=str(30 + i)) for i in range(1, 5)])
    assert _click(app) is app.receipt
    assert app.selected == [(expected_ref, 0)] and app.clicks == 1
