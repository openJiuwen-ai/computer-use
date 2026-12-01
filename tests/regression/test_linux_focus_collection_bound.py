# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep the provider's focused-object query out of huge virtual content and resume it around managed containers."""

import importlib
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

# A provider that creates this many virtual children for one query has left
# any bounded search; a spreadsheet's provider would go on until memory ends.
PROVIDER_LIMIT = 10_000


class States(set):
    def contains(self, flag):
        return flag in self


class Node:
    def __init__(self, name, parent=None, *, role="panel", states=("SHOWING", "VISIBLE"), interfaces=()):
        self.name, self.parent, self.role = name, parent, role
        self.children, self.interfaces = [], list(interfaces)
        self.states = States(states)
        if parent is not None:
            parent.children.append(self)


class Virtual(Node):
    """A container managing children that its provider creates on request."""

    def __init__(self, name, parent, count, *, role="table", focused_child=None):
        super().__init__(name, parent, role=role, states=("SHOWING", "VISIBLE", "MANAGES_DESCENDANTS"))
        self.count, self.focused_child = count, focused_child
        self.created = {"provider": 0, "client": 0}

    def child(self, index, *, provider):
        self.created["provider" if provider else "client"] += 1
        if self.created["provider"] > PROVIDER_LIMIT:
            pytest.fail("The provider's focused-object query walked a container's virtual children.")
        states = ("SHOWING", "VISIBLE", "FOCUSED") if index == self.focused_child else ("VISIBLE",)
        cell = Node(f"{self.name}-cell-{index}", role="table cell", states=states)
        cell.parent, cell.index = self, index
        return cell


def child_count(obj):
    return obj.count if isinstance(obj, Virtual) else len(obj.children)


def child_at(obj, index, *, provider=False):
    return obj.child(index, provider=provider) if isinstance(obj, Virtual) else obj.children[index]


def index_in_parent(obj):
    if hasattr(obj, "index"):
        return obj.index
    return -1 if obj.parent is None else obj.parent.children.index(obj)


def provider_matches(scope, rule, _order, count, traverse):
    """The provider's canonical Collection walk below any object: children of matches included."""
    wanted, kind = rule
    found = []

    def matches(obj):
        hits = [flag for flag in wanted if flag in obj.states]
        return len(hits) == len(wanted) if kind == "all" else bool(hits)

    def visit(obj):
        for index in range(child_count(obj)):
            if len(found) >= count:
                return
            child = child_at(obj, index, provider=True)
            if matches(child):
                found.append(child)
            if traverse:
                visit(child)

    visit(scope)
    return found


@pytest.fixture(scope="module")
def native_modules():
    source = Path(__file__).resolve().parents[2] / "os_adapter/linux/src"
    with patch.object(sys, "path", [str(source), *sys.path]):
        return SimpleNamespace(
            sequence=importlib.import_module("computer_use_linux.control.native_sequence_receiver"),
            protocol=importlib.import_module("computer_use_linux.contracts.protocol"),
        )


@pytest.fixture
def window(native_modules):
    root = Node("root", role="frame", interfaces=("Collection",))
    context = native_modules.protocol.Request(time.monotonic() + 5, threading.Event())
    flags = ("FOCUSED", "EDITABLE", "READ_ONLY", "MANAGES_DESCENDANTS", "SHOWING", "VISIBLE")
    atspi = SimpleNamespace(
        Accessible=SimpleNamespace(
            get_state_set=lambda obj: obj.states,
            get_parent=lambda obj: obj.parent,
            get_index_in_parent=index_in_parent,
            get_role_name=lambda obj: obj.role,
            get_interfaces=lambda obj: obj.interfaces,
            get_child_count=child_count,
            get_child_at_index=child_at,
        ),
        StateType=SimpleNamespace(**{flag: flag for flag in flags}),
        StateSet=States,
        CollectionMatchType=SimpleNamespace(ALL="all", ANY="any"),
        CollectionSortOrder=SimpleNamespace(CANONICAL="canonical"),
        MatchRule=SimpleNamespace(new=lambda states, kind, *_: (set(states), kind)),
        Collection=SimpleNamespace(get_matches=provider_matches),
    )
    ax = SimpleNamespace(
        native_key=lambda obj: obj.name,
        live=lambda obj: None,
        call=lambda method, *args: method(*args),
        pump=lambda: None,
        begin=lambda _: None,
        glib=SimpleNamespace(Error=RuntimeError),
        ctx=context,
        focus_events={},
        atspi=atspi,
    )
    backend = SimpleNamespace(
        ax=ax,
        desktop=SimpleNamespace(active=lambda: "x-window", focus_belongs=lambda _: True, keyboard_focus=lambda: 77),
    )
    x_window = SimpleNamespace(key="x-window", accessible=root)

    def capture(target=None):
        # App and desktop typing name no control; typing on an element names it.
        return native_modules.sequence.NativeSequenceReceiver(
            backend, x_window, context, recipients=SimpleNamespace(hint=None), obj=target
        )

    return SimpleNamespace(root=root, ax=ax, capture=capture, failure=native_modules.protocol.Failure)


def text_field(name, parent, *, focused):
    field = Node(name, parent, role="text", interfaces=("Text", "EditableText"))
    field.states.add("EDITABLE")
    if focused:
        field.states.add("FOCUSED")
    return field


def spreadsheet(window, *, focused):
    pane = Node("pane", window.root, role="root pane")
    document = Node("document", pane, role="document spreadsheet")
    sheet = Virtual("sheet", document, 1 << 30)
    toolbar = Node("toolbar", pane, role="tool bar")
    return sheet, text_field("name-box", toolbar, focused=focused)


def places_and_files(window, *, rows, focused_place=None, controls_before=0):
    header = Node("header", window.root, role="tool bar")
    for index in range(controls_before):
        Node(f"control-{index}", header, role="push button")
    sidebar = Node("sidebar", window.root, role="scroll pane")
    places = Node("places", sidebar, role="list box", states=("SHOWING", "VISIBLE", "MANAGES_DESCENDANTS"))
    for index in range(11):
        item = Node(f"place-{index}", places, role="list item")
        if index == focused_place:
            item.states.add("FOCUSED")
    files = Node("files", window.root, role="table", states=("SHOWING", "VISIBLE", "MANAGES_DESCENDANTS"))
    for index in range(rows * 4):
        Node(f"file-cell-{index}", files, role="table cell")
    return places, files


@pytest.mark.parametrize("reported", (True, False), ids=("field-reports-focus", "no-focus-reported"))
def test_field_after_a_huge_sheet_is_found_without_reading_its_cells(window, reported):
    # A spreadsheet's name field has keyboard focus. The sheet comes first in
    # document order and reports a billion cells; no search may read them.
    sheet, name_box = spreadsheet(window, focused=reported)

    sequence = window.capture()

    assert sheet.created == {"provider": 0, "client": 0}
    assert sequence.obj is (name_box if reported else None)
    sequence.validate()


def test_provider_resumes_after_a_huge_sheet_beyond_the_tree_budget(window):
    menu = Node("menu", window.root)
    for index in range(1100):
        Node(f"command-{index}", menu)
    sheet, field = spreadsheet(window, focused=True)

    sequence = window.capture()

    assert sequence.obj is field
    assert sequence.source == "collection"
    assert sheet.created == {"provider": 0, "client": 0}
    sequence.validate()


def test_file_list_focused_as_its_window_opens_is_the_receiver(window):
    # No focus event was seen yet. An unfocused managed list of places comes
    # before the focused file list of 300 rows, more than the tree walk reads.
    _, files = places_and_files(window, rows=300)
    files.states.add("FOCUSED")

    sequence = window.capture()

    assert sequence.obj is files
    sequence.validate()


@pytest.mark.parametrize("target", ("app", "list"))
def test_item_alone_focused_inside_a_small_managed_list_is_the_receiver(window, target):
    # The list of places does not report focus; one of its items does. More
    # controls come before it than the tree walk reads.
    places, _ = places_and_files(window, rows=10, focused_place=3, controls_before=1100)

    sequence = window.capture(places if target == "list" else None)

    assert sequence.obj is places.children[3]
    sequence.validate()


def test_field_after_a_managed_document_of_one_child_is_found(window):
    # A text document manages one page before a search field in its toolbar,
    # with more controls on the way than the tree walk reads.
    pane = Node("pane", window.root, role="root pane")
    document = Node("document", pane, role="document text", states=("SHOWING", "VISIBLE", "MANAGES_DESCENDANTS"))
    page = Node("page", document, role="page")
    for index in range(3):
        Node(f"paragraph-{index}", page, role="paragraph")
    menus = Node("menus", pane, role="menu bar")
    for index in range(1100):
        Node(f"command-{index}", menus, role="push button")
    find = text_field("find", Node("find-bar", pane, role="tool bar"), focused=True)

    sequence = window.capture()

    assert sequence.obj is find
    sequence.validate()


def test_tree_walk_takes_over_when_parents_do_not_lead_back_to_the_window(window):
    # The sheet's parent chain ends at another frame: the later siblings are
    # unknown to the provider search, and the bounded tree walk decides.
    sheet, name_box = spreadsheet(window, focused=True)
    other = Node("other-frame", role="frame")
    other.children.append(sheet)
    sheet.parent = other

    sequence = window.capture()

    assert sequence.obj is name_box
    assert sequence.source == "tree"
    assert sheet.created == {"provider": 0, "client": 0}
    sequence.validate()


@pytest.mark.parametrize("read", ("state", "live"))
@pytest.mark.parametrize("addressed", (False, True), ids=("app", "field"))
def test_temporary_provider_read_failure_uses_tree_fallback(window, read, addressed):
    # The first state read of the container fails once; the tree walk then finds the field.
    container = Node("managed", window.root, states=("SHOWING", "VISIBLE", "MANAGES_DESCENDANTS"))
    field = text_field("field", window.root, focused=True)
    owner, name = (window.ax, "live") if read == "live" else (window.ax.atspi.Accessible, "get_state_set")
    original, failed = getattr(owner, name), False

    def once(obj, *args):
        nonlocal failed
        if not failed and obj is container:
            failed = True
            if read == "state":
                return None
            raise window.failure("The native target could not be read.", "observation_incomplete")
        return original(obj, *args)

    with patch.object(owner, name, once):
        sequence = window.capture(field if addressed else None)

    assert failed
    assert sequence.obj is field
    assert sequence.source == "tree"
    sequence.validate()


@pytest.mark.parametrize("code", ("cancelled", "deadline_exceeded"))
def test_provider_request_failure_does_not_enter_tree_fallback(window, native_modules, code):
    container = Node("managed", window.root, states=("SHOWING", "VISIBLE", "MANAGES_DESCENDANTS"))
    text_field("field", window.root, focused=True)
    failure = window.failure("The request cannot continue.", code)
    discovery = native_modules.sequence.NativeFocusDiscovery(window.ax, window.root, window.ax.ctx)

    def live(obj):
        if obj is container:
            raise failure

    with patch.object(window.ax, "live", live), patch.object(discovery, "_walk") as walk:
        with pytest.raises(window.failure) as raised:
            discovery.discover()

    assert raised.value is failure
    walk.assert_not_called()


@pytest.mark.parametrize("addressed", (False, True), ids=("app", "field"))
def test_sibling_budget_preserves_the_receiver_after_searched_subtrees(window, addressed):
    Node("managed", window.root, states=("SHOWING", "VISIBLE", "MANAGES_DESCENDANTS"))
    menu = Node("menu", window.root)
    for index in range(1100):
        Node(f"command-{index}", menu)
    for index in range(127):
        Node(f"sibling-{index}", window.root)
    field = text_field("field", window.root, focused=True)

    sequence = window.capture(field if addressed else None)

    assert sequence.obj is field
    assert sequence.source == "tree"
    sequence.validate()


def test_looping_provider_answers_exhaust_the_step_budget_and_use_the_tree(window):
    container = Node("managed", window.root, states=("SHOWING", "VISIBLE", "MANAGES_DESCENDANTS"))
    field = text_field("field", window.root, focused=True)
    calls = 0

    def matches(*_):
        nonlocal calls
        calls += 1
        assert calls <= 256
        return [container]

    with patch.object(window.ax.atspi.Collection, "get_matches", matches):
        sequence = window.capture()

    assert calls == 256
    assert sequence.obj is field
    assert sequence.source == "tree"
    sequence.validate()


def test_completed_provider_search_without_focus_still_walks_the_tree(window):
    sheet, _ = spreadsheet(window, focused=False)
    with patch.object(window.ax.atspi.Accessible, "get_child_at_index", wraps=child_at) as children:
        sequence = window.capture()

    assert any(call.args[0] is window.root for call in children.call_args_list)
    assert sequence.obj is None
    assert sequence.source == "x11"
    assert sheet.created == {"provider": 0, "client": 0}


@pytest.mark.parametrize("count", (None, 1, 65536), ids=("ordinary", "small", "at-limit"))
def test_bounded_scopes_keep_their_provider_queries_and_receiver(window, count):
    if count is None:
        field = text_field("field", Node("panel", window.root), focused=True)
        scopes = [window.root]
    else:
        container = Virtual("rows", window.root, count, focused_child=0)
        scopes = [window.root, container]

    with patch.object(window.ax.atspi.Collection, "get_matches", wraps=provider_matches) as queries:
        sequence = window.capture()

    rule = ({"FOCUSED", "MANAGES_DESCENDANTS"}, "any")
    assert [call.args for call in queries.call_args_list] == [(scope, rule, "canonical", 1, True) for scope in scopes]
    if count is None:
        assert sequence.obj is field
    else:
        assert sequence.obj.parent is container
        assert sequence.obj.index == 0
    assert sequence.source == "collection"
    sequence.validate()


def test_known_limit_focus_only_inside_an_oversized_managed_list(window):
    # Past 65,536 children no search enters an unfocused managed container,
    # even when an item inside it is focused. Check the child-read bound;
    # this case makes no claim that recipient discovery is complete.
    pane = Node("pane", window.root, role="root pane")
    huge = Virtual("rows", pane, 70_000, role="list", focused_child=3)
    text_field("field", Node("toolbar", pane, role="tool bar"), focused=False)

    window.capture()

    assert huge.created == {"provider": 0, "client": 0}
