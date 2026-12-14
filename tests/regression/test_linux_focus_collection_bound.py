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

    def capture(target=None, *, pointer_focused=False):
        # App and desktop typing name no control; typing on an element names
        # it, after focusing it with the pointer or not.
        return native_modules.sequence.NativeSequenceReceiver(
            backend,
            x_window,
            context,
            recipients=SimpleNamespace(hint=None),
            obj=target,
            pointer_focused=pointer_focused,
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


def test_field_is_found_when_the_sheet_s_parents_do_not_lead_back_to_the_window(window):
    # The sheet's parent chain ends at another frame, so the place of the
    # provider's match cannot be read. The search reads the window's children
    # itself, asks the provider about each, and reaches the field.
    sheet, name_box = spreadsheet(window, focused=True)
    other = Node("other-frame", role="frame")
    other.children.append(sheet)
    sheet.parent = other

    sequence = window.capture()

    assert sequence.obj is name_box
    assert sequence.source == "collection"
    assert sheet.created == {"provider": 0, "client": 0}
    sequence.validate()


@pytest.mark.parametrize("read", ("state", "live"))
@pytest.mark.parametrize("addressed", (False, True), ids=("app", "field"))
def test_temporary_read_failure_does_not_end_the_search(window, read, addressed):
    # The first state read of the container fails once. The search goes on
    # from the container's place and finds the field.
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
    assert sequence.source == "collection"
    sequence.validate()


@pytest.mark.parametrize(
    "unreadable", ("defunct", "no-states", "no-reply", "no-child-count", "no-child", "no-reply-for-the-child")
)
@pytest.mark.parametrize("addressed", (False, True), ids=("app", "field"))
def test_object_that_cannot_be_read_does_not_keep_the_search_from_the_receiver(window, unreadable, addressed):
    # A panel after the managed container cannot be read at all: it is
    # defunct, its states or its child count do not come, or the window
    # returns no object at its index. The provider's one query on develop
    # never reads that panel and finds the field. The search does not read
    # below the panel either, and goes on after it.
    Node("managed", window.root, states=MANAGED)
    panel = Node("panel", window.root)
    Node("button", panel, role="push button")
    field = text_field("field", window.root, focused=True)
    accessible, live = window.ax.atspi.Accessible, window.ax.live

    def alive(obj):
        if obj is panel and unreadable == "defunct":
            raise window.failure("Native accessible is defunct.", "stale_target")
        return live(obj)

    def states(obj):
        if obj is panel and unreadable == "no-reply":
            raise RuntimeError("no reply")
        return None if obj is panel and unreadable == "no-states" else obj.states

    def count(obj):
        return -1 if obj is panel and unreadable == "no-child-count" else child_count(obj)

    def child(obj, index):
        found = child_at(obj, index)
        if found is panel and unreadable == "no-reply-for-the-child":
            raise RuntimeError("no reply")
        return None if found is panel and unreadable == "no-child" else found

    with (
        patch.object(window.ax, "live", alive),
        patch.object(accessible, "get_state_set", states),
        patch.object(accessible, "get_child_count", count),
        patch.object(accessible, "get_child_at_index", child),
    ):
        sequence = window.capture(field if addressed else None)

    assert sequence.obj is field
    assert sequence.source == "collection"


@pytest.mark.parametrize("addressed", (False, True), ids=("app", "editor"))
def test_editor_inside_a_container_whose_states_fail_once_is_still_the_first_receiver(window, addressed):
    # The focused editor is inside a small managed container, and a field
    # after the container reports focus too. The container's states cannot be
    # read when the search reaches it. Its child count can, so the provider
    # is still asked about it and answers with the editor, the first focused
    # object of the window, as on develop.
    managed = Node("managed", window.root, states=MANAGED)
    Node("row", managed)
    editor = text_field("editor", managed, focused=True)
    text_field("field", window.root, focused=True)
    reads = []

    def states(obj):
        if obj is managed:
            reads.append(obj)
            if len(reads) == 2:
                return None
        return obj.states

    with patch.object(window.ax.atspi.Accessible, "get_state_set", states):
        sequence, queries = capture_with_queries(window, editor if addressed else None)

    assert len(reads) >= 2
    assert queries == [("root", 1), ("managed", 1)]
    assert sequence.obj is editor
    assert sequence.source == "collection"
    sequence.validate()


@pytest.mark.parametrize("scope", ("window", "panel"))
def test_scope_whose_children_cannot_be_counted_is_still_asked_about(window, scope):
    # The child count of the window, or of a panel after a managed container,
    # cannot be read. Neither manages its descendants, so the provider is
    # asked about it, as on develop, and answers with the field inside it.
    if scope == "panel":
        Node("managed", window.root, states=MANAGED)
    panel = Node("panel", window.root)
    field = text_field("field", panel, focused=True)
    uncounted = window.root if scope == "window" else panel

    def count(obj):
        return -1 if obj is uncounted else child_count(obj)

    with patch.object(window.ax.atspi.Accessible, "get_child_count", count):
        sequence, queries = capture_with_queries(window)

    assert queries == ([("root", 1)] if scope == "window" else [("root", 1), ("panel", 1)])
    assert sequence.obj is field
    assert sequence.source == "collection"


def test_managed_container_whose_children_cannot_be_counted_is_left_unread(window):
    # A managed container that cannot be counted may be an oversized one: the
    # provider is not asked about it, and the search goes on after it.
    first = Node("managed", window.root, states=MANAGED)
    sheet = Virtual("sheet", window.root, 1 << 30)
    field = text_field("field", window.root, focused=True)

    def count(obj):
        return -1 if obj is sheet else child_count(obj)

    with patch.object(window.ax.atspi.Accessible, "get_child_count", count):
        sequence, queries = capture_with_queries(window)

    assert queries == [("root", 1)]
    assert first.children == [] and sheet.created == {"provider": 0, "client": 0}
    assert sequence.obj is field
    assert sequence.source == "collection"


def test_object_of_unreadable_states_and_too_many_children_is_left_unread(window):
    # A container of 70,000 children after the managed one returns no states.
    # It cannot be told from an oversized managed container, so the provider
    # is not asked about it and none of its children is read.
    Node("managed", window.root, states=MANAGED)
    huge = Virtual("rows", window.root, 70_000, role="list")
    field = text_field("field", window.root, focused=True)

    def states(obj):
        return None if obj is huge else obj.states

    with patch.object(window.ax.atspi.Accessible, "get_state_set", states):
        sequence, queries = capture_with_queries(window)

    assert queries == [("root", 1)]
    assert huge.created == {"provider": 0, "client": 0}
    assert sequence.obj is field
    assert sequence.source == "collection"


def test_children_that_cannot_be_read_count_as_objects_the_search_reads(window):
    # A panel after the managed container reports a million children and
    # returns none of them. Each one the search asks for counts, so the
    # search ends at its bound instead of asking for them all. The tree walk
    # that follows stops at the first one, as on develop.
    Node("managed", window.root, states=MANAGED)
    panel = Virtual("panel", window.root, 1_000_000, role="panel")
    panel.states.discard("MANAGES_DESCENDANTS")
    text_field("field", window.root, focused=True)
    asked = []

    def child(obj, index):
        if obj is panel:
            asked.append(index)
            return None
        return child_at(obj, index)

    with (
        patch.object(window.ax.atspi.Collection, "get_matches", lambda scope, *_: [window.root.children[0]]),
        patch.object(window.ax.atspi.Accessible, "get_child_at_index", child),
    ):
        with pytest.raises(window.failure, match="search is incomplete"):
            window.capture(window.root.children[2])

    assert len(asked) < 2048 + 2


def test_container_inside_an_object_whose_states_cannot_be_read_is_still_searched(window):
    # The provider answers with a managed container inside a panel whose
    # states cannot be read. The container cannot be placed through that
    # panel, so the search reads the window's children itself. The panel's
    # child count can be read, so the provider is asked about the panel, and
    # the search goes on to the field after it.
    panel = Node("panel", window.root)
    Node("managed", panel, states=MANAGED)
    field = text_field("field", window.root, focused=True)
    live = window.ax.live

    def alive(obj):
        if obj is panel:
            raise window.failure("Native accessible is defunct.", "stale_target")
        return live(obj)

    with patch.object(window.ax, "live", alive):
        sequence, queries = capture_with_queries(window)

    assert queries == [("root", 1), ("panel", 1)]
    assert sequence.obj is field
    assert sequence.source == "collection"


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


MANAGED = ("SHOWING", "VISIBLE", "MANAGES_DESCENDANTS")


def searched_menu(parent):
    menu = Node(f"{parent.name}-menu", parent)
    for index in range(1100):
        Node(f"{parent.name}-command-{index}", menu)
    return menu


def container(parent, kind):
    """An empty managed container, which the provider reads past, or an oversized one, which it does not."""
    if kind == "oversized":
        return Virtual(f"{parent.name}-rows", parent, 70_000, role="list")
    return Node(f"{parent.name}-managed", parent, states=MANAGED)


def controls(parent, count, *, children=0):
    """Controls after a container. One with children costs a provider query when the client reads it."""
    made = [Node(f"{parent.name}-sibling-{index}", parent) for index in range(count)]
    for control in made:
        for index in range(children):
            Node(f"{control.name}-child-{index}", control)
    return made


def capture_with_queries(window, target=None):
    """Capture, and return the receiver with the provider's queries: the object asked about and the matches asked for."""
    with patch.object(window.ax.atspi.Collection, "get_matches", wraps=provider_matches) as queries:
        sequence = window.capture(target)
    return sequence, [(call.args[0].name, call.args[3]) for call in queries.call_args_list]


@pytest.mark.parametrize("addressed", (False, True), ids=("app", "field"))
@pytest.mark.parametrize("menu", ("before", "after"))
def test_receiver_after_a_managed_container_and_its_siblings_is_found(window, addressed, menu):
    # More controls than the tree walk reads lie in a menu, before or after an
    # empty managed container. 128 controls follow, then the focused field.
    # The provider answers for the window, and for the menu when the search
    # meets it; the container and the controls have no children and need no
    # query.
    if menu == "before":
        searched_menu(window.root)
    container(window.root, "bounded")
    if menu == "after":
        searched_menu(window.root)
    controls(window.root, 128)
    field = text_field("field", window.root, focused=True)

    sequence, queries = capture_with_queries(window, field if addressed else None)

    assert sequence.obj is field
    assert sequence.source == "collection"
    assert queries == ([("root", 1)] if menu == "before" else [("root", 1), ("root-menu", 1)])
    sequence.validate()


@pytest.mark.parametrize("kind", ("bounded", "oversized"))
@pytest.mark.parametrize("focused", (0, 70, 1099))
def test_receiver_among_many_controls_after_a_container_is_found(window, kind, focused):
    # A menu of 1,100 controls comes first, and 1,100 controls follow the
    # container: each run is more than the tree walk reads. The provider
    # answered for the menu, and the search reads the controls itself.
    searched_menu(window.root)
    container(window.root, kind)
    made = controls(window.root, 1100)
    made[focused].states.add("FOCUSED")

    sequence = window.capture()

    assert sequence.obj is made[focused]
    assert sequence.source == "collection"


@pytest.mark.parametrize("receiver", ("inside", "after"))
def test_search_goes_on_in_document_order_from_a_nested_oversized_container(window, receiver):
    # The oversized container is in a box, in a group, in a panel, and the
    # window and the panel start with a menu. What follows the container at
    # each level comes first, then what follows the panel in the window.
    # Neither menu is asked about again.
    searched_menu(window.root)
    panel = Node("panel", window.root)
    searched_menu(panel)
    huge = container(Node("box", Node("group", panel)), "oversized")
    inside = controls(panel, 140)[-1]
    after = text_field("field", window.root, focused=True)
    if receiver == "inside":
        inside.states.add("FOCUSED")

    sequence, queries = capture_with_queries(window)

    assert sequence.obj is (inside if receiver == "inside" else after)
    assert sequence.source == "collection"
    assert queries == [("root", 1)]
    assert huge.created == {"provider": 0, "client": 0}
    sequence.validate()


def test_search_leaves_a_hidden_scope_and_goes_on_after_it(window):
    # The oversized container is inside a closed panel that kept a focused
    # control. The search reads nothing more below the panel, as the tree walk
    # does, and reaches the field.
    panel = Node("closed", window.root, states=())
    container(panel, "oversized")
    controls(panel, 128)
    text_field("retained", panel, focused=True)
    field = text_field("field", window.root, focused=True)

    sequence = window.capture()

    assert sequence.obj is field
    assert sequence.source == "collection"
    sequence.validate()


@pytest.mark.parametrize("kind", ("bounded", "oversized"))
def test_focused_table_after_a_container_is_the_receiver(window, kind):
    # The focused file list holds more cells than the tree walk reads. It is
    # the first FOCUSED object, as the provider answers on develop, and its
    # cells are not read.
    container(window.root, kind)
    controls(window.root, 128)
    files = Node("files", window.root, role="table", states=(*MANAGED, "FOCUSED"))
    for index in range(1200):
        Node(f"file-cell-{index}", files, role="table cell")
    reads = []
    original = window.ax.atspi.Accessible.get_child_at_index

    def read(obj, index):
        reads.append(obj)
        return original(obj, index)

    with patch.object(window.ax.atspi.Accessible, "get_child_at_index", read):
        sequence = window.capture()

    assert sequence.obj is files
    assert sequence.source == "collection"
    assert files not in reads
    sequence.validate()


@pytest.mark.parametrize("parent", ("another-frame", "a-table-that-does-not-hold-it"))
def test_container_whose_place_cannot_be_read_is_reached_from_the_window_down(window, parent):
    # The oversized container is inside a panel whose parent is another
    # frame, or a table of 70,000 rows, where no place is read and no row is
    # created. The search reads the window's children
    # itself and asks the provider about each: once more about the menu, then
    # about the panel, where the container is placed and the search goes on.
    searched_menu(window.root)
    panel = Node("panel", window.root)
    container(panel, "oversized")
    controls(panel, 128)
    field = text_field("field", window.root, focused=True)
    if parent == "another-frame":
        panel.parent = Node("other-frame", role="frame")
        panel.parent.children.append(panel)
    else:
        panel.parent, panel.index = Virtual("other-rows", None, 70_000), 5

    sequence, queries = capture_with_queries(window)

    assert sequence.obj is field
    assert sequence.source == "collection"
    assert queries == [("root", 1), ("root-menu", 1), ("panel", 1)]
    if parent != "another-frame":
        assert panel.parent.created == {"provider": 0, "client": 0}
        panel.parent = window.root
    sequence.validate()


@pytest.mark.parametrize("reported", (-1, 0, 5), ids=("no-index", "index-too-small", "index-too-large"))
def test_control_that_misreports_its_index_is_looked_up_in_its_parent(window, reported):
    # GTK 3 gives the content box of a dialog with a header bar the index of
    # the header bar. The panel around the oversized container is the
    # window's fourth child. It reports no index, the index of the title
    # before it, or the index of the field after it. The search goes on after
    # the place the window really holds the panel at: the menu is not asked
    # about again and the field is not passed over.
    Node("title", window.root)
    Node("buttons", window.root)
    searched_menu(window.root)
    panel = Node("panel", window.root)
    container(panel, "oversized")
    controls(panel, 3)
    Node("status", window.root)
    field = text_field("field", window.root, focused=True)
    original = window.ax.atspi.Accessible.get_index_in_parent

    def index(obj):
        return reported if obj is panel else original(obj)

    with patch.object(window.ax.atspi.Accessible, "get_index_in_parent", index):
        sequence, queries = capture_with_queries(window)

    assert sequence.obj is field
    assert sequence.source == "collection"
    assert queries == [("root", 1)]
    sequence.validate()


@pytest.mark.parametrize("kind", ("bounded", "oversized"))
def test_provider_answers_for_every_panel_after_a_container(window, kind):
    # 300 panels follow the container, each with a child, and the field is in
    # the last one. The search reads each panel and the provider answers for
    # it: no panel's children are read by the client.
    container(window.root, kind)
    panels = controls(window.root, 300, children=1)
    field = text_field("field", panels[-1], focused=True)

    with patch.object(window.ax.atspi.Accessible, "get_child_at_index", wraps=child_at) as children:
        sequence, queries = capture_with_queries(window)

    assert queries == [("root", 1), *((panel.name, 1) for panel in panels)]
    assert not [call for call in children.call_args_list if call.args[0] in panels]
    assert sequence.obj is field
    assert sequence.source == "collection"
    sequence.validate()


@pytest.mark.parametrize("count", (2044, 2045), ids=("last-object-read", "one-object-too-far"))
def test_search_reads_2048_objects_itself(window, native_modules, count):
    # The window, the read that places the container, the container and the
    # controls after it are what the search reads itself, 2,048 objects at
    # most. The field is the last of them, or
    # the next one: the search is then incomplete, the tree walk cannot read
    # the window either, and the key goes to the focused X window.
    container(window.root, "oversized")
    controls(window.root, count)
    field = text_field("field", window.root, focused=True)

    sequence = window.capture()

    assert native_modules.sequence.NativeFocusDiscovery.SEARCH_READS == 2048
    assert (sequence.obj, sequence.source) == ((field, "collection") if count == 2044 else (None, "x11"))


def test_reads_that_place_a_match_count_as_objects_the_search_reads(window):
    # The provider answers every query with a container whose parents form a
    # loop, so its place is never found below the object asked about. Each
    # parent read to place it counts, and the search ends at its bound
    # instead of following the loop for every object of the window.
    loop = Node("loop", states=MANAGED)
    loop.parent = Node("around", loop)
    loop.parent.children.append(loop)
    current = window.root
    for index in range(300):
        current = Node(f"level-{index}", current)
    field = text_field("field", window.root, focused=True)

    with (
        patch.object(window.ax.atspi.Collection, "get_matches", lambda *_: [loop]),
        patch.object(window.ax.atspi.Accessible, "get_parent", wraps=lambda obj: obj.parent) as parents,
    ):
        sequence = window.capture()

    # 2,048 reads for the search; the tree walk and the receiver's own path
    # read parents as well.
    assert parents.call_count < 2048 + 1024
    assert sequence.obj is field
    assert sequence.source == "tree"


def test_bounded_container_after_many_others_is_still_asked_about(window):
    # 300 lists of one row come first, then a list of 2,000 rows, then the
    # field. The provider is asked about each list, the long one included,
    # and the client reads no row.
    for index in range(300):
        Node(f"list-{index}-row", Node(f"list-{index}", window.root, role="list", states=MANAGED))
    rows = Virtual("rows", window.root, 2000, role="list")
    field = text_field("field", window.root, focused=True)

    sequence = window.capture()

    assert sequence.obj is field
    assert sequence.source == "collection"
    assert rows.created == {"provider": 2000, "client": 0}


def test_known_limit_place_far_from_a_misreported_index(window):
    # The panel around the oversized container reports no index, and the
    # window holds it after 2,500 controls. Each child read to find its place
    # counts as an object the search reads, so the search ends there instead
    # of reading them all. Check the read bound; this case makes no claim
    # that recipient discovery is complete.
    controls(window.root, 2500)
    panel = Node("panel", window.root)
    container(panel, "oversized")
    text_field("field", window.root, focused=True)
    original = window.ax.atspi.Accessible.get_index_in_parent
    reads = []

    def index(obj):
        return -1 if obj is panel else original(obj)

    def read(obj, position):
        reads.append(obj)
        return child_at(obj, position)

    with patch.object(window.ax.atspi.Accessible, "get_index_in_parent", index):
        with patch.object(window.ax.atspi.Accessible, "get_child_at_index", read):
            sequence = window.capture()

    # The search read the window, placed the container in the panel with one
    # child read, and had 2,045 reads left for the window's children; the tree
    # walk read 1,024.
    assert len(reads) == 1 + 2045 + 1024
    assert (sequence.obj, sequence.source) == (None, "x11")


def test_many_bounded_containers_keep_the_receiver(window):
    # 260 lists of four rows come before the field. The search asks the
    # provider about each one and goes on after it.
    for index in range(260):
        rows = Node(f"list-{index}", window.root, role="list", states=MANAGED)
        for row in range(4):
            Node(f"list-{index}-row-{row}", rows)
    field = text_field("field", window.root, focused=True)

    sequence = window.capture()

    assert sequence.obj is field
    assert sequence.source == "collection"
    sequence.validate()


def test_container_that_appears_during_the_search_is_not_read_by_the_provider(window):
    # While the search runs, a sheet appears at the start of a panel, just
    # before the provider is asked about that panel. Every query asks for one
    # match and stops at containers that manage their descendants, so the
    # provider stops at the sheet without reading a cell.
    Virtual("list", window.root, 100, role="list")
    panel = Node("panel", window.root)
    Node("button", panel, role="push button")
    field = text_field("field", window.root, focused=True)
    asked, sheets = [], []

    def matches(scope, rule, order, count, traverse):
        asked.append((scope.name, count, rule))
        if scope is panel and not sheets:
            sheets.append(Virtual("sheet", panel, 1 << 30))
            panel.children.insert(0, panel.children.pop())
        return provider_matches(scope, rule, order, count, traverse)

    with patch.object(window.ax.atspi.Collection, "get_matches", matches):
        sequence = window.capture()

    rule = ({"FOCUSED", "MANAGES_DESCENDANTS"}, "any")
    assert asked == [("root", 1, rule), ("list", 1, rule), ("panel", 1, rule)]
    assert sheets[0].created == {"provider": 0, "client": 0}
    assert sequence.obj is field
    assert sequence.source == "collection"


def test_failed_query_leaves_the_tree_walk_to_decide(window):
    # Unchanged from develop: when the provider does not answer, the tree
    # walk searches the window.
    container(window.root, "bounded")
    controls(window.root, 20, children=2)
    field = text_field("field", window.root, focused=True)
    calls = []

    def fail(*args):
        calls.append(args[0].name)
        raise RuntimeError("no reply")

    with patch.object(window.ax.atspi.Collection, "get_matches", fail):
        sequence = window.capture()

    assert calls == ["root"]
    assert sequence.obj is field
    assert sequence.source == "tree"
    sequence.validate()


@pytest.mark.parametrize("answer", ("none", "two-matches"))
def test_provider_answer_that_is_not_one_match_leaves_the_tree_walk_to_decide(window, answer):
    # The provider answers with no list, or with more matches than it was
    # asked for. Its answers are not used further, and the tree walk searches
    # the window.
    field = text_field("field", window.root, focused=True)
    answers = {"none": None, "two-matches": [field, field]}

    with patch.object(window.ax.atspi.Collection, "get_matches", lambda *_: answers[answer]):
        sequence = window.capture()

    assert sequence.obj is field
    assert sequence.source == "tree"
    sequence.validate()


def test_provider_that_names_the_asked_object_itself_does_not_stop_the_search(window):
    # The provider names the same container whatever it is asked about. Asked
    # about that container, its answer has no place below it: the search
    # reads the container's children itself and goes on.
    managed = Node("managed", window.root, states=MANAGED)
    Node("row", managed)
    field = text_field("field", window.root, focused=True)
    calls = []

    def matches(scope, _rule, _order, count, _traverse):
        calls.append((scope.name, count))
        return [managed]

    with patch.object(window.ax.atspi.Collection, "get_matches", matches):
        sequence = window.capture()

    assert calls == [("root", 1), ("managed", 1)]
    assert sequence.obj is field
    assert sequence.source == "collection"
    sequence.validate()


def test_focused_match_is_returned_without_reading_its_place(window):
    # The focused sheet's parent is another frame. The provider names it, and
    # that is the answer: the search reads no child to place it and asks
    # nothing more.
    sheet, _ = spreadsheet(window, focused=False)
    sheet.states.add("FOCUSED")
    other = Node("other-frame", role="frame")
    other.children.append(sheet)
    sheet.parent = other

    with patch.object(window.ax.atspi.Accessible, "get_child_at_index", wraps=child_at) as children:
        _, queries = capture_with_queries(window)

    assert queries == [("root", 1)]
    assert children.call_count == 0


def test_focused_window_is_not_the_receiver_the_search_returns(window):
    window.root.states.add("FOCUSED")
    field = text_field("field", window.root, focused=True)

    sequence = window.capture()

    assert sequence.obj is field
    assert sequence.source == "collection"


def test_search_passes_a_closed_panel_that_it_reads_itself(window):
    # The oversized container is in a panel whose parent is another frame, so
    # the search reads the window's children itself. The next one is a closed
    # panel that kept a focused control: nothing below it is read or asked
    # about.
    panel = Node("panel", window.root)
    container(panel, "oversized")
    closed = Node("closed", window.root, states=())
    text_field("retained", closed, focused=True)
    field = text_field("field", window.root, focused=True)
    panel.parent = Node("other-frame", role="frame")
    panel.parent.children.append(panel)

    sequence = window.capture()

    assert sequence.obj is field
    assert sequence.source == "collection"
    sequence.validate()


@pytest.mark.parametrize("addressed", (False, True), ids=("app", "field"))
def test_receiver_that_moves_behind_the_search_is_found_by_the_tree_walk(window, addressed):
    # While the search reads the controls after an oversized container, the
    # focused field and the menu change places. The field is now behind the
    # search, which ends without it; the tree walk has its own nodes and
    # finds the field as the window's second object.
    searched_menu(window.root)
    container(window.root, "oversized")
    made = controls(window.root, 140)
    field = text_field("field", window.root, focused=True)
    original, moved = window.ax.atspi.Accessible.get_state_set, []

    def states(obj):
        if obj is made[100] and not moved:
            children = window.root.children
            children[0], children[-1] = children[-1], children[0]
            moved.append(True)
        return original(obj)

    with patch.object(window.ax.atspi.Accessible, "get_state_set", states):
        sequence = window.capture(field if addressed else None)

    assert moved
    assert sequence.obj is field
    assert sequence.source == "tree"
    sequence.validate()


def test_search_that_reads_too_many_objects_leaves_the_tree_walk_its_nodes(window):
    # 2,400 controls follow an oversized container: more objects than the
    # search may read. Meanwhile a focused field appears at the start of the
    # window. The search is incomplete, and the tree walk, with nodes of its
    # own, finds the field as the window's second object.
    container(window.root, "oversized")
    made = controls(window.root, 2400)
    field = text_field("field", window.root, focused=True)
    window.root.children.remove(field)
    original, moved, read = window.ax.atspi.Accessible.get_state_set, [], set()

    def states(obj):
        read.add(obj.name)
        if obj is made[500] and not moved:
            window.root.children.insert(0, field)
            moved.append(True)
        return original(obj)

    with patch.object(window.ax.atspi.Accessible, "get_state_set", states):
        sequence = window.capture()

    assert moved
    # The search stopped after 2,048 objects of its own; the tree walk then
    # read the window again and the field.
    assert len(read) <= 2049
    assert sequence.obj is field
    assert sequence.source == "tree"
    sequence.validate()


def test_window_larger_than_the_node_budget_without_focus_is_still_reported(window, native_modules):
    # Unchanged: the reading of a named control has its own allowance, and
    # the tree walk still reports a window it cannot read in full.
    for index in range(1100):
        Node(f"control-{index}", window.root)
    discovery = native_modules.sequence.NativeFocusDiscovery(window.ax, window.root, window.ax.ctx)

    with pytest.raises(window.failure, match="exceeded its initial budget"):
        discovery.discover()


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


def oversized_list(window, *, focused_child, controls=0):
    pane = Node("pane", window.root, role="root pane")
    toolbar = Node("toolbar", pane, role="tool bar")
    for index in range(controls):
        Node(f"control-{index}", toolbar, role="push button")
    huge = Virtual("rows", pane, 70_000, role="list", focused_child=focused_child)
    text_field("field", toolbar, focused=False)
    return pane, huge


def test_known_limit_focus_only_inside_an_oversized_managed_list(window):
    # Past 65,536 children no search of the window enters an unfocused managed
    # container, even when an item inside it is focused, and app typing names
    # no control. Check the child-read bound; this case makes no claim that
    # recipient discovery is complete.
    _, huge = oversized_list(window, focused_child=3)

    window.capture()

    assert huge.created == {"provider": 0, "client": 0}


@pytest.mark.parametrize(
    ("target", "controls"),
    (("list", 0), ("list", 1100), ("item", 0), ("item", 1100), ("pane", 0)),
    ids=("list", "list-in-a-window-past-the-node-budget", "item", "item-in-a-window-past-the-node-budget", "pane"),
)
def test_item_alone_focused_inside_an_addressed_oversized_list_is_the_receiver(window, target, controls):
    # Typing on an element names a control: the list, the item, or a pane
    # around the list. The provider finds no focus outside the list and is not
    # asked to search it; the items are read in order for the named control,
    # before the tree walk would spend its nodes on the window's controls.
    pane, huge = oversized_list(window, focused_child=3, controls=controls)
    item = huge.child(3, provider=False)
    huge.created["client"] = 0

    sequence = window.capture({"list": huge, "pane": pane, "item": item}[target])

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 0 if target == "item" else 4}
    sequence.validate()


def test_named_control_is_not_walked_when_the_search_met_no_oversized_container(window):
    # Nothing is focused and no container is oversized: nothing more is read
    # for the named pane, and typing on it reads what app typing reads.
    pane, huge = oversized_list(window, focused_child=None, controls=50)
    huge.count = 100
    with patch.object(window.ax.atspi.Accessible, "get_child_at_index", wraps=child_at) as children:
        window.capture()
        app_reads = children.call_count
        with pytest.raises(window.failure, match="no observed current keyboard recipient"):
            window.capture(pane)

    assert children.call_count == 2 * app_reads


@pytest.mark.parametrize("target", ("list", "pane"))
def test_item_inside_an_oversized_list_is_the_receiver_after_a_pointer_focus(window, target):
    # After a pointer focus the search starts at the named control, not at
    # the window: the list is read as the start of that search, or as an
    # oversized container inside the named pane.
    pane, huge = oversized_list(window, focused_child=3)

    sequence = window.capture(huge if target == "list" else pane, pointer_focused=True)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


def test_first_of_two_addressed_oversized_lists_is_read_first(window):
    pane = Node("pane", window.root, role="root pane")
    first = Virtual("first", pane, 70_000, role="list", focused_child=2)
    second = Virtual("second", pane, 70_000, role="list", focused_child=1)

    sequence = window.capture(pane)

    assert (sequence.obj.parent, sequence.obj.index) == (first, 2)
    assert second.created == {"provider": 0, "client": 0}


def test_oversized_list_outside_the_named_control_is_not_read(window):
    # The list with the focused item is not in the named pane, so it is not
    # read for it, and typing on the pane has no receiver to go to.
    named = Node("named", window.root, role="root pane")
    Node("button", named, role="push button")
    _, huge = oversized_list(window, focused_child=3)

    with pytest.raises(window.failure, match="no observed current keyboard recipient"):
        window.capture(named)

    assert huge.created == {"provider": 0, "client": 0}


def test_named_list_is_read_before_the_tree_walk_after_a_retained_hidden_focus(window):
    # After the search passed over the named list, the provider answers with
    # a focused object in a closed panel, which is not the receiver. The list
    # comes before everything the search did not reach, so it is read first:
    # its focused item is the first focused object of the window, the one the
    # provider answers with on develop.
    _, huge = oversized_list(window, focused_child=3)
    closed = Node("closed", Node("panel", window.root), states=())
    text_field("retained", closed, focused=True)
    text_field("other", window.root, focused=True)

    sequence = window.capture(huge)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


def test_unreadable_container_does_not_keep_another_from_being_read(window):
    # Two oversized containers were passed over. The sheet's parent is another
    # frame, so its place under the window cannot be read; the named list is
    # read all the same.
    sheet, _ = spreadsheet(window, focused=False)
    other = Node("other-frame", role="frame")
    other.children.append(sheet)
    sheet.parent = other
    huge = Virtual("rows", window.root, 70_000, role="list", focused_child=3)

    sequence = window.capture(huge)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert sheet.created == {"provider": 0, "client": 0}
    sequence.validate()


def test_named_list_is_read_before_the_tree_walk_when_the_search_failed(window):
    # After the search passed over the named list, a state read fails once,
    # so the search is not complete. The list is read first all the same: its
    # focused item comes before the field that the tree walk would find.
    _, huge = oversized_list(window, focused_child=3)
    failing = Node("panel", window.root)
    Node("button", failing, role="push button")
    text_field("other", window.root, focused=True)
    original, failed = window.ax.atspi.Accessible.get_state_set, []

    def once(obj):
        if obj is failing and not failed:
            failed.append(True)
            return None
        return original(obj)

    with patch.object(window.ax.atspi.Accessible, "get_state_set", once):
        sequence = window.capture(huge)

    assert failed
    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


@pytest.mark.parametrize("target", ("list", "pane"))
def test_named_list_is_read_when_neither_search_can_read_the_whole_window(window, target):
    # 2,400 controls follow the pane of the named list: more objects than the
    # search may read, and more than the tree walk reads. The search passed
    # over the list before it ran out, so the list is read before the tree
    # walk, which would end with its budget error.
    pane, huge = oversized_list(window, focused_child=3)
    controls(window.root, 2400)

    sequence = window.capture(huge if target == "list" else pane)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


def test_focused_editor_below_an_item_of_the_named_list_is_the_receiver(window):
    # The third row of the named list holds an editor, and the editor alone
    # is focused. Reading the list goes below its rows.
    class Rows(Virtual):
        def child(self, index, *, provider):
            row = super().child(index, provider=provider)
            if index == 2:
                text_field("editor", row, focused=True)
            return row

    pane = Node("pane", window.root, role="root pane")
    rows = Rows("rows", pane, 70_000, role="list")

    sequence = window.capture(rows)

    assert (sequence.obj.name, sequence.obj.parent.index, sequence.obj.parent.parent) == ("editor", 2, rows)
    assert sequence.source == "collection"
    assert rows.created["provider"] == 0


def test_each_of_two_addressed_oversized_lists_has_a_share_of_the_reads(window):
    # The focus is in the second list. The first does not take all the reads.
    pane = Node("pane", window.root, role="root pane")
    first = Virtual("first", pane, 70_000, role="list")
    second = Virtual("second", pane, 70_000, role="list", focused_child=2)

    sequence = window.capture(pane)

    assert (sequence.obj.parent, sequence.obj.index) == (second, 2)
    assert first.created == {"provider": 0, "client": 512}
    sequence.validate()


def test_container_forwarding_observes_the_item_inside_the_requested_oversized_list(window, native_modules):
    # Typing on a container first asks which control inside it holds focus.
    _, huge = oversized_list(window, focused_child=3)
    current = importlib.import_module("computer_use_linux.control.native_current_receiver")
    service = current.NativeCurrentReceiver(
        SimpleNamespace(ax=window.ax), SimpleNamespace(keep=lambda _surface, obj: obj.name), None
    )

    evidence = service._observe(huge, {"surface": "s"}, SimpleNamespace(accessible=window.root), window.ax.ctx)

    assert evidence == {"state": "confirmed", "node": "rows-cell-3", "ancestors": ["rows"]}
    assert huge.created == {"provider": 0, "client": 4}


def test_focused_oversized_list_is_still_searched_for_its_focused_item(window):
    # Unchanged: a focused container is not passed over, whatever its size.
    # Without a provider search the tree walk narrows to the focused list and
    # finds the focused item inside it.
    window.root.interfaces.remove("Collection")
    huge = Virtual("rows", window.root, 70_000, role="list", focused_child=3)
    huge.states.add("FOCUSED")

    sequence = window.capture()

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}


def test_app_typing_under_a_focused_scope_reads_no_oversized_list(window):
    # App typing names no control, so the tree walk that narrows to a focused
    # pane passes over the oversized list below it. This differs from develop,
    # whose tree walk reads the list and answers with its focused item. Check
    # the read bound; this case makes no claim that recipient discovery is
    # complete.
    window.root.interfaces.remove("Collection")
    pane = Node("pane", window.root, states=("SHOWING", "VISIBLE", "FOCUSED"))
    huge = Virtual("rows", pane, 70_000, role="list", focused_child=3)

    sequence = window.capture()

    assert sequence.obj is pane
    assert huge.created == {"provider": 0, "client": 0}


@pytest.mark.parametrize(
    "search",
    (
        "no-provider-search",
        "container-at-a-misreported-index",
        "panel-at-an-unknown-position",
        "panel-at-a-misreported-index",
    ),
)
def test_item_of_the_named_list_comes_before_a_focused_field_after_it(window, search):
    # An item of the named list is focused, and so is a field later in the
    # window, behind a pane or a panel whose place is hard to read: there is
    # no provider search, or a control reports an index that its parent does
    # not confirm, or its parent is another frame. The item is the first
    # focused object of the window, as the provider answers on develop, and
    # the list is read for it before the field is taken as the receiver.
    pane = Node("pane", window.root)
    huge = Virtual("rows", pane, 70_000, role="list", focused_child=3)
    misplaced = None
    if search == "no-provider-search":
        window.root.interfaces.remove("Collection")
    elif search == "container-at-a-misreported-index":
        misplaced = pane
    else:
        panel = Node("panel", window.root)
        container(panel, "oversized")
        controls(panel, 128)
        if search == "panel-at-an-unknown-position":
            panel.parent = Node("other-frame", role="frame")
            panel.parent.children.append(panel)
        else:
            misplaced = panel
    text_field("field", window.root, focused=True)
    original = window.ax.atspi.Accessible.get_index_in_parent
    # The misplaced control answers with the index of the field, the window's
    # last child, so that resuming after it would pass over the field.
    index_of_field = len(window.root.children) - 1

    def index(obj):
        return index_of_field if obj is misplaced else original(obj)

    with patch.object(window.ax.atspi.Accessible, "get_index_in_parent", index):
        sequence = window.capture(huge)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


@pytest.mark.parametrize("focused_child", (None, 3), ids=("list-without-focus", "item-focused-too"))
def test_receiver_inside_the_named_pane_is_kept_without_reading_its_list(window, focused_child):
    # The named pane holds an oversized list and, after it, the focused field.
    # The field is the pane's own receiver, so the list is not read for the
    # pane, also when one of its items reports focus as well.
    pane = Node("pane", window.root, role="root pane")
    huge = Virtual("rows", pane, 70_000, role="list", focused_child=focused_child)
    field = text_field("field", pane, focused=True)

    sequence = window.capture(pane)

    assert sequence.obj is field
    assert sequence.source == "collection"
    assert huge.created == {"provider": 0, "client": 0}
    sequence.validate()


def test_named_list_without_focus_is_read_before_another_receiver_is_reported(window):
    # Nothing in the named list is focused, and a field outside it is. The
    # list comes first in the window, so its items are read, 1,024 at most,
    # before typing on it is refused for the field.
    _, huge = oversized_list(window, focused_child=None)
    text_field("other", window.root, focused=True)

    with pytest.raises(window.failure, match="independent control"):
        window.capture(huge)

    assert huge.created == {"provider": 0, "client": 1024}


@pytest.mark.parametrize("search", ("pointer-focus", "no-provider-search"))
def test_named_list_is_read_in_its_place_by_the_tree_walk(window, search):
    # Without a provider search, after a pointer focus or in a window that
    # offers no Collection, the tree walk reads the named pane. 1,100 controls
    # follow the list, more than the tree walk reads. The list is read where
    # the walk meets it, with reads of its own, so its focused item is found
    # before the walk runs out of nodes.
    pane, huge = oversized_list(window, focused_child=3)
    controls(pane, 1100)
    if search == "no-provider-search":
        window.root.interfaces.remove("Collection")

    sequence = window.capture(pane, pointer_focused=search == "pointer-focus")

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert sequence.source == "tree"
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


def test_named_list_is_read_by_the_tree_walk_after_a_search_that_did_not_reach_it(window):
    # The provider's answer about the window is not a list of matches, so the
    # search ends before it passed over anything. The tree walk that follows
    # reads the named list where it meets it.
    _, huge = oversized_list(window, focused_child=3)

    with patch.object(window.ax.atspi.Collection, "get_matches", lambda *_: None):
        sequence = window.capture(huge)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert sequence.source == "tree"
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


def test_receiver_with_unreadable_parents_is_reported_as_on_develop_for_a_named_sheet(window):
    # The Name Box is focused and its toolbar's parent is another frame, as
    # with LibreOffice 7.3. It is not known to be inside the named sheet, so
    # the sheet is read first, 1,024 cells at most. No cell is focused, and
    # typing on the sheet fails as it does without a named control.
    sheet, _ = spreadsheet(window, focused=True)
    toolbar = sheet.parent.parent.children[1]
    toolbar.parent = Node("other-frame", role="frame")
    toolbar.parent.children.append(toolbar)

    with pytest.raises(window.failure, match="no confirmed working-window path") as raised:
        window.capture(sheet)

    assert raised.value.code == "stale_target"
    assert sheet.created == {"provider": 0, "client": 1024}


def test_item_of_the_named_list_is_found_when_the_later_receiver_cannot_be_placed(window):
    # An item of the list in the named pane is focused, and so is a field
    # after the pane. One read of the field's parents fails, so the field is
    # not known to be inside the pane: the list is read, and its item is the
    # first focused object of the window.
    pane = Node("pane", window.root, role="root pane")
    huge = Virtual("rows", pane, 70_000, role="list", focused_child=3)
    field = text_field("field", window.root, focused=True)
    live, reads = window.ax.live, []

    def alive(obj):
        if obj is field:
            reads.append(obj)
            if len(reads) == 2:
                raise window.failure("Cannot query the native target: timeout", "observation_incomplete")
        return live(obj)

    with patch.object(window.ax, "live", alive):
        sequence = window.capture(pane)

    assert len(reads) >= 2
    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    sequence.validate()


def test_second_named_list_is_still_read_after_the_first_one_s_receiver_is_gone(window):
    # The named pane holds two oversized lists. A row of the first reports
    # focus when the list is read and no longer when the receiver is checked.
    # The reading goes on from that row and then in the second list, whose
    # focused row is the receiver.
    pane = Node("pane", window.root, role="root pane")
    Virtual("first", pane, 70_000, role="list", focused_child=2)
    second = Virtual("second", pane, 70_000, role="list", focused_child=1)
    reads = []

    def states(obj):
        if obj.name == "first-cell-2":
            reads.append(obj)
            if len(reads) > 1:
                return States(obj.states - {"FOCUSED"})
        return obj.states

    with patch.object(window.ax.atspi.Accessible, "get_state_set", states):
        sequence = window.capture(pane)

    assert len(reads) > 1
    assert (sequence.obj.parent, sequence.obj.index) == (second, 1)
    assert sequence.source == "tree"


@pytest.mark.parametrize("unreadable", ("states", "child-count"))
def test_row_that_cannot_be_read_does_not_end_the_reading_of_a_named_list(window, unreadable):
    # The first row of the named list returns no states, or no child count.
    # The rows after it are still read, and the focused one is the receiver.
    _, huge = oversized_list(window, focused_child=3)

    def states(obj):
        return None if (unreadable, obj.name) == ("states", "rows-cell-0") else obj.states

    def count(obj):
        return -1 if (unreadable, obj.name) == ("child-count", "rows-cell-0") else child_count(obj)

    with (
        patch.object(window.ax.atspi.Accessible, "get_state_set", states),
        patch.object(window.ax.atspi.Accessible, "get_child_count", count),
    ):
        sequence = window.capture(huge)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}


def test_reading_of_a_named_list_goes_on_after_a_receiver_that_lost_focus(window):
    # Two rows of the named list report focus when it is read. The first no
    # longer does when the receiver is checked, as when the focus moves down
    # the list meanwhile. The reading goes on from that row, and the second
    # one is the receiver.
    class Rows(Virtual):
        def child(self, index, *, provider):
            row = super().child(index, provider=provider)
            if index == 5:
                row.states.update(("SHOWING", "FOCUSED"))
            return row

    pane = Node("pane", window.root, role="root pane")
    rows = Rows("rows", pane, 70_000, role="list", focused_child=2)
    reads = []

    def states(obj):
        if obj.name == "rows-cell-2":
            reads.append(obj)
            if len(reads) > 1:
                return States(obj.states - {"FOCUSED"})
        return obj.states

    with patch.object(window.ax.atspi.Accessible, "get_state_set", states):
        sequence = window.capture(rows)

    assert len(reads) > 1
    assert (sequence.obj.parent, sequence.obj.index) == (rows, 5)
    assert rows.created == {"provider": 0, "client": 6}


def test_discovery_reads_a_named_list_again_on_its_next_call(window, native_modules):
    # What one discovery read and passed over is not kept for the next one.
    _, huge = oversized_list(window, focused_child=3)
    discovery = native_modules.sequence.NativeFocusDiscovery(window.ax, window.root, window.ax.ctx)

    first, _ = discovery.discover(addressed=huge)
    huge.focused_child = 5
    second, _ = discovery.discover(addressed=huge)

    assert (first.index, second.index) == (3, 5)
    assert huge.created == {"provider": 0, "client": 4 + 6}


def test_hidden_item_of_the_named_list_is_not_the_receiver(window):
    # The second row of the named list kept FOCUSED although it is not
    # showing. Reading the list passes it, as the tree walk does, and the
    # focused row after it is the search's answer.
    class Rows(Virtual):
        def child(self, index, *, provider):
            row = super().child(index, provider=provider)
            if index == 1:
                row.states = States(("FOCUSED",))
            return row

    pane = Node("pane", window.root, role="root pane")
    rows = Rows("rows", pane, 70_000, role="list", focused_child=3)

    sequence = window.capture(rows)

    assert (sequence.obj.parent, sequence.obj.index) == (rows, 3)
    assert sequence.source == "collection"
    sequence.validate()


def test_named_list_under_a_focused_pane_is_read_when_the_tree_walk_narrows(window):
    # No provider search. The pane around the named list reports focus, and
    # so does an item of the list. The tree walk narrows to the pane, as on
    # develop, and still reads the named list below it.
    window.root.interfaces.remove("Collection")
    pane, huge = oversized_list(window, focused_child=3)
    pane.states.add("FOCUSED")

    sequence = window.capture(huge)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


def test_known_limit_second_named_list_met_by_the_tree_walk(window):
    # No provider search, and the named pane holds two oversized lists. The
    # tree walk reads each where it meets it, and the first one takes the
    # 1,024 reads of the discovery. Check the read bound; this case makes no
    # claim that recipient discovery is complete.
    window.root.interfaces.remove("Collection")
    pane = Node("pane", window.root, role="root pane")
    first = Virtual("first", pane, 70_000, role="list")
    second = Virtual("second", pane, 70_000, role="list", focused_child=2)

    with pytest.raises(window.failure, match="no observed current keyboard recipient"):
        window.capture(pane)

    assert (first.created["client"], second.created["client"]) == (1024, 0)


def test_reading_a_named_list_in_its_place_leaves_the_tree_walk_its_nodes(window):
    # No provider search, and nothing in the named pane's list is focused. Its
    # items are read with reads of their own, 1,024 at most, and the tree walk
    # still has its nodes for the 900 controls before the focused field.
    window.root.interfaces.remove("Collection")
    pane, huge = oversized_list(window, focused_child=None)
    controls(pane, 900)
    field = text_field("last", pane, focused=True)

    sequence = window.capture(pane)

    assert sequence.obj is field
    assert sequence.source == "tree"
    assert huge.created == {"provider": 0, "client": 1024}
    sequence.validate()


def test_addressed_oversized_list_is_read_without_a_provider_search(window):
    # The window offers no Collection: the tree walk reads the window, and
    # reads the named list where it meets it.
    _, huge = oversized_list(window, focused_child=3)
    window.root.interfaces.remove("Collection")

    sequence = window.capture(huge)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


@pytest.mark.parametrize("target", ("list", "pane"))
def test_addressed_oversized_list_in_a_pane_among_other_controls_is_read(window, target):
    # A managed container comes first and 140 controls follow the pane: the
    # search passes the list, finds no focus in the window, and the list is
    # read for the named control.
    container(window.root, "bounded")
    pane = Node("pane", window.root, role="root pane")
    huge = Virtual("rows", pane, 70_000, role="list", focused_child=3)
    for index in range(140):
        Node(f"root-sibling-{index}", window.root)

    sequence = window.capture(huge if target == "list" else pane)

    assert (sequence.obj.parent, sequence.obj.index) == (huge, 3)
    assert huge.created == {"provider": 0, "client": 4}
    sequence.validate()


def test_search_inside_an_oversized_list_reads_its_items(window, native_modules):
    _, huge = oversized_list(window, focused_child=3)
    discovery = native_modules.sequence.NativeFocusDiscovery(window.ax, window.root, window.ax.ctx)

    found, path = discovery.discover(subtree=huge)

    assert (found.parent, found.index) == (huge, 3)
    assert path == ("rows-cell-3", "rows", "pane", "root")
    assert huge.created == {"provider": 0, "client": 4}


@pytest.mark.parametrize("ending", ("allowance", "failed-read"))
def test_reading_an_addressed_oversized_list_cannot_fail_a_known_receiver(window, ending):
    # A focus event named an item far inside the list. Reading the list ends
    # before that item, at its allowance or at an item that cannot be read.
    # Neither is a failure, and the known receiver is kept.
    _, huge = oversized_list(window, focused_child=5000)
    item = huge.child(5000, provider=False)
    huge.created["client"] = 0
    window.ax.focus_events[item.name] = item
    original = window.ax.atspi.Accessible.get_child_at_index

    def read(obj, index):
        return None if (ending, obj, index) == ("failed-read", huge, 2) else original(obj, index)

    with patch.object(window.ax.atspi.Accessible, "get_child_at_index", read):
        sequence = window.capture(huge)

    assert sequence.obj is item
    assert huge.created["provider"] == 0
    assert huge.created["client"] == (2 if ending == "failed-read" else 1024)
    sequence.validate()


@pytest.mark.parametrize("code", ("cancelled", "deadline_exceeded"))
def test_request_failure_while_reading_an_addressed_oversized_list_is_raised(window, native_modules, code):
    _, huge = oversized_list(window, focused_child=5000)
    failure = window.failure("The request cannot continue.", code)
    discovery = native_modules.sequence.NativeFocusDiscovery(window.ax, window.root, window.ax.ctx)
    original = window.ax.atspi.Accessible.get_child_at_index

    def read(obj, index):
        if obj is huge and index == 2:
            raise failure
        return original(obj, index)

    with patch.object(window.ax.atspi.Accessible, "get_child_at_index", read):
        with pytest.raises(window.failure) as raised:
            discovery.discover(addressed=huge)

    assert raised.value is failure


@pytest.mark.parametrize("items", ("distinct", "one-object"))
def test_known_limit_focus_far_inside_an_addressed_oversized_list(window, items):
    # No event named the item, and it lies past what is read of the named
    # list, also when the list answers every index with one object.
    # Check the read bounds; this case makes no claim that recipient discovery
    # is complete.
    _, huge = oversized_list(window, focused_child=5000)
    shared = Node("rows-cell", role="table cell", states=("VISIBLE",))
    shared.parent, shared.index = huge, 0
    original, reads = window.ax.atspi.Accessible.get_child_at_index, []

    def read(obj, index):
        if obj is not huge:
            return original(obj, index)
        reads.append(index)
        return shared if items == "one-object" else original(obj, index)

    with patch.object(window.ax.atspi.Accessible, "get_child_at_index", read):
        with pytest.raises(window.failure):
            window.capture(huge)

    assert huge.created["provider"] == 0
    assert reads == list(range(1024))
