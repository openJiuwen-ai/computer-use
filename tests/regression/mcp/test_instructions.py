# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The delivered prompt must contain an accurate, self-contained SDK reference."""

import ast
import asyncio
import builtins
import re
from importlib.resources import files
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use_mcp.instructions import DESCRIPTION
from computer_use_mcp.server import ComputerUseServer
from mcp import types


def api_reference(description):
    blocks = re.findall(r"```python\n(.*?)```", description, re.DOTALL)
    references = [block for block in blocks if "class Computer:" in block]
    assert len(references) == 1, "Deliver the API reference once, without requiring another document read"
    return ast.parse(references[0])


def class_methods(module, name):
    definition = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == name)
    methods = {}
    for node in definition.body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            # Computer lifetime belongs to the MCP host, not to model scripts.
            if name == "Computer" and node.name == "close":
                continue
            methods.setdefault(node.name, []).append(
                (
                    ast.dump(node.args),
                    ast.dump(node.returns),
                    [ast.dump(decorator) for decorator in node.decorator_list],
                )
            )
    return methods


@pytest.mark.parametrize(
    "name", ["Computer", "App", "Element", "Observation", "DragGesture", "TouchGesture", "Frame", "FrameStream"],
)
def test_documented_operations_match_the_public_interface(name):
    reference = api_reference(DESCRIPTION)
    public = ast.parse(files("computer_use").joinpath("__init__.pyi").read_text(encoding="utf-8"))
    assert class_methods(reference, name) == class_methods(public, name)


def test_documented_api_is_self_contained():
    reference = api_reference(DESCRIPTION)
    defined = {"self"}
    for node in reference.body:
        if isinstance(node, ast.ImportFrom):
            defined.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.ClassDef):
            defined.add(node.name)
        elif isinstance(node, ast.Assign):
            defined.update(target.id for target in node.targets if isinstance(target, ast.Name))
    # Type annotations must resolve inside the reference, without an omitted SDK type file.
    defined.update(vars(builtins))
    referenced = {
        node.id for node in ast.walk(reference) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }
    assert referenced <= defined


def test_documented_visual_types_match_the_public_interface():
    def visual_shapes(module):
        classes = {node.name: node for node in module.body if isinstance(node, ast.ClassDef)}
        shapes = {}
        for name in ("VisualRef", "VisualElement", "VisualElementInfo", "VisualIndex"):
            definition = classes[name]
            if ast.get_docstring(definition) is not None:
                definition.body.pop(0)
            shapes[name] = ast.dump(definition)
        shapes["Observation.visual"] = next(
            ast.dump(member)
            for member in classes["Observation"].body
            if isinstance(member, ast.AnnAssign) and ast.unparse(member.target) == "visual"
        )
        for member in classes["Observation"].body:
            if isinstance(member, ast.AnnAssign) and ast.unparse(member.target) in ("text", "screenshot"):
                shapes["Observation." + ast.unparse(member.target)] = ast.dump(member)
        return shapes

    reference = api_reference(DESCRIPTION)
    public = ast.parse(files("computer_use").joinpath("__init__.pyi").read_text(encoding="utf-8"))
    assert visual_shapes(reference) == visual_shapes(public)


def test_native_press_and_window_order_are_distinct_from_click_delivery():
    # A compact button can omit its native press. The full catalogue is still
    # available from the captured element without another live read.
    action_help = DESCRIPTION.split("def open_menu(", 1)[1].split("def perform_action(", 1)[0]
    assert "read_details" in action_help
    assert "AXPress" in action_help and "click" in action_help
    assert re.search(r"raise a window.*active app", " ".join(DESCRIPTION.split()))


def test_mcp_tool_list_delivers_the_api_reference():
    server = ComputerUseServer()
    handler = server.server.request_handlers[types.ListToolsRequest]
    result = asyncio.run(handler(types.ListToolsRequest(method="tools/list")))
    tool = next(tool for tool in result.root.tools if tool.name == "computer_use")
    assert tool.description == DESCRIPTION
    api_reference(tool.description)


def workflow_example(fragment):
    blocks = re.findall(r"```python\n(.*?)```", DESCRIPTION, re.DOTALL)
    (example,) = [block for block in blocks if fragment in block and "class Computer:" not in block]
    return example


@pytest.mark.parametrize(("count", "stops"), [(1, ()), (2, ()), (0, ()), (1, ("timeout",))])
def test_named_window_example_reads_only_the_identified_window(count, stops):
    computer = Mock(spec=["app", "list_windows"])
    choices = [SimpleNamespace(title="Report", app_id=3 + i, window_ref=7 + i) for i in range(count)]
    choices.append(SimpleNamespace(title="Notes", app_id=1, window_ref=5))
    computer.list_windows.return_value = SimpleNamespace(windows=choices, stop_reasons=stops)
    scope = {"computer": computer, "display_name": "Editor", "title": "Report"}
    exec(workflow_example("computer.list_windows("), scope)  # noqa: S102 - run the shipped Python example
    computer.list_windows.assert_called_once_with(app_name="Editor")
    if count == 1 and not stops:
        computer.app.assert_called_once_with(3)
        # The first read is full. Let later reads of this target use the delivered baseline.
        computer.app.return_value.read.assert_called_once_with(window=7, view="tree")
    else:
        computer.app.assert_not_called()


@pytest.mark.parametrize("attached", [None, "old value", "updated"])
def test_write_example_checks_the_current_action_and_never_replays_it(attached):
    button, app = Mock(), Mock()
    button.click.return_value.observation = None if attached is None else SimpleNamespace(text=attached)
    app.element.return_value = button
    scope = {"button_name": "Apply", "app": app, "window_ref": 7, "confirms": lambda obs: obs.text == "updated"}
    app.read.return_value = SimpleNamespace(text="pending")
    exec(workflow_example("result.observation"), scope)  # noqa: S102 - run the shipped Python example
    app.element.assert_called_once_with("Apply", window=7)
    assert scope["verified"] is (attached == "updated")
    button.click.assert_called_once_with()
    if attached == "updated":
        app.read.assert_not_called()
        assert scope["after"] is button.click.return_value.observation
    else:
        app.read.assert_called_once_with(window=7, view="tree", full=True)
        assert scope["after"] is app.read.return_value


def test_examples_use_direct_reads():
    examples = re.findall(r"```python\n(.*?)```", DESCRIPTION, re.DOTALL)
    example_lines = [line for example in examples for line in example.splitlines()]
    assert "computer.list_apps()" in example_lines
    assert "app.read()" in example_lines
    assert 'app.read(view="both", visual="auto")' in example_lines
    assert not re.search(
        r"\bprint(?:\(|\s+)`?\w+\.(?:list_apps|list_windows|document|read|read_text|read_details|status)\(", DESCRIPTION
    )


@pytest.mark.parametrize(
    ("owner", "method"),
    [
        ("Computer", "document"),
        ("Computer", "list_apps"),
        ("Computer", "list_windows"),
        ("Computer", "read"),
        ("App", "read"),
        ("Element", "read"),
        ("Element", "read_text"),
        ("VisualElement", "read_text"),
        ("Observation", "read_details"),
        ("DragGesture", "status"),
        ("DragGesture", "move_and_observe"),
    ],
)
def test_read_reference_explains_automatic_output(owner, method):
    reference = DESCRIPTION.split(f"class {owner}:\n", 1)[1].split("\nclass ", 1)[0]
    comments = re.search(rf"((?:    # [^\n]+\n)+)(?:    @staticmethod\n)?    def {method}\(", reference)
    assert comments and re.search(r"automatically (?:prints|displays)\b", comments[1], re.IGNORECASE)
