# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Current-receiver queries over independently declared AT-SPI focus, text and parent paths."""

from pathlib import Path
from types import SimpleNamespace

import pytest


class Node:
    def __init__(self, role, parent=None, *, focused=False, editable=False, interfaces=()):
        self.role = role
        self.parent = parent
        self.children = []
        if parent:
            parent.children.append(self)
        self.interfaces = list(interfaces)
        self.states = {"SHOWING", "VISIBLE"}
        if focused:
            self.states.add("FOCUSED")
        if editable:
            self.states.add("EDITABLE")


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "os_adapter/linux/src"))
    from computer_use_linux.control.native_current_receiver import NativeCurrentReceiver

    queried_children = []

    def child_count(node):
        queried_children.append(node)
        return len(node.children)

    flags = ("FOCUSED", "EDITABLE", "READ_ONLY", "SHOWING", "VISIBLE", "MANAGES_DESCENDANTS")
    access = SimpleNamespace(
        get_role_name=lambda node: node.role,
        get_interfaces=lambda node: node.interfaces,
        get_parent=lambda node: node.parent,
        get_state_set=lambda node: SimpleNamespace(contains=node.states.__contains__),
        get_child_count=child_count,
        get_child_at_index=lambda node, i: node.children[i],
    )
    context = SimpleNamespace(check=lambda: None)
    bus = SimpleNamespace(
        atspi=SimpleNamespace(Accessible=access, StateType=SimpleNamespace(**{name: name for name in flags})),
        glib=SimpleNamespace(Error=OSError),
        call=lambda method, *args: method(*args),
        live=lambda node: None,
        native_key=id,
        pump=lambda: None,
        ctx=context,
        focus_events={},
    )
    root = Node("frame")
    receiver = NativeCurrentReceiver(
        SimpleNamespace(ax=bus), SimpleNamespace(keep=lambda surface, node: id(node)), None
    )

    def observe(scope):
        return receiver._observe(scope, {"surface": "window"}, SimpleNamespace(accessible=root), context)

    return SimpleNamespace(root=root, events=bus.focus_events, observe=observe, queried_children=queried_children)


@pytest.mark.parametrize("event", [True, False])
def test_unknown_focus_scope_refines_to_actual_editor(provider, event):
    scope = Node("custom surface", provider.root, focused=True)
    editor = Node("custom editor", scope, focused=True, editable=True, interfaces=["Text", "EditableText"])
    Node("label", editor)
    if event:
        provider.events[id(scope)] = scope
    observed = provider.observe(scope)
    assert (observed["state"], observed["node"], observed["ancestors"]) == ("confirmed", id(editor), [id(scope)])


@pytest.mark.parametrize("host_role", ["custom focus scope", "text"])
def test_ancestor_focus_notification_can_be_refined_inside_narrower_requested_scope(provider, host_role):
    host = Node(host_role, provider.root, focused=True, editable=True, interfaces=["Text"])
    scope = Node("grouping", host)
    editor = Node("entry", scope, focused=True, editable=True, interfaces=["Text"])
    provider.events[id(host)] = host
    observed = provider.observe(scope)
    assert (observed["state"], observed["node"], observed["ancestors"]) == ("confirmed", id(editor), [id(scope)])


def test_unfocused_child_is_not_a_recipient_and_independent_focus_stays_a_conflict(provider):
    host = Node("custom focus scope", provider.root, focused=True)
    scope = Node("grouping", host)
    Node("entry", scope, editable=True, interfaces=["EditableText"])
    provider.events[id(host)] = host
    assert provider.observe(scope)["state"] != "confirmed"
    sibling = Node("other", provider.root, focused=True)
    provider.events[id(sibling)] = sibling
    assert provider.observe(host)["state"] == "conflict"


def test_composite_text_provider_still_refines_to_focused_child(provider):
    scope = Node("text", provider.root, focused=True, editable=True, interfaces=["Document", "Text", "EditableText"])
    editor = Node("entry", scope, focused=True, editable=True, interfaces=["Text"])
    provider.events[id(scope)] = scope
    assert provider.observe(scope)["node"] == id(editor)


@pytest.mark.parametrize("trait", ["READ_ONLY", "MANAGES_DESCENDANTS"])
def test_declared_text_interface_does_not_mask_positive_descendant_focus(provider, trait):
    scope = Node("custom editor", provider.root, focused=True, editable=True, interfaces=["Text"])
    scope.states.add(trait)
    editor = Node("entry", scope, focused=True, editable=True, interfaces=["Text", "EditableText"])
    provider.events[id(scope)] = scope
    assert provider.observe(scope)["node"] == id(editor)


def test_sibling_focus_does_not_enumerate_the_siblings_children(provider):
    requested = Node("custom owner", provider.root)
    sibling = Node("custom owner", provider.root, focused=True)
    provider.events[id(sibling)] = sibling
    assert provider.observe(requested)["state"] == "conflict"
    assert sibling not in provider.queried_children


def test_text_interface_on_a_custom_composite_does_not_hide_its_focused_editor(provider):
    scope = Node(
        "custom edit composite", provider.root, focused=True, editable=True, interfaces=["Text", "EditableText"]
    )
    editor = Node("entry", scope, focused=True, editable=True, interfaces=["EditableText"])
    provider.events[id(scope)] = scope
    assert provider.observe(scope)["node"] == id(editor)
    assert editor not in provider.queried_children
