# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public SDK and MCP contracts, independent of git and GUI access."""

import ast
import asyncio
import inspect
import typing
from collections.abc import Mapping
from copy import deepcopy
from importlib.resources import files
from itertools import chain
from unittest.mock import AsyncMock, Mock

import computer_use as sdk
import pytest
from computer_use.client import images
from computer_use.interaction.agent.pipeline import AgentInterfacePipeline
from computer_use.interaction.query.instances.pipeline import ApplicationDiscoveryPipeline
from computer_use.session.interfaces import ApplicationReferences
from computer_use_mcp.instructions import DESCRIPTION
from computer_use_mcp.runtime import Runtime
from computer_use_mcp.server import ComputerUseServer
from mcp import types


@pytest.fixture(scope="module")
def stub():
    source = files(sdk).joinpath("__init__.pyi").read_text(encoding="utf-8")
    return ast.parse(source)


def test_public_sdk_declarations_and_exports(stub):
    exports = next(item for item in stub.body if isinstance(item, ast.Assign) and item.targets[0].id == "__all__")
    declared = {item.name for item in stub.body if isinstance(item, ast.ClassDef) and not item.name.startswith("_")}
    listed = set(ast.literal_eval(exports.value))
    assert declared <= listed
    assert set(sdk.__all__) == listed
    assert all(hasattr(sdk, name) for name in sdk.__all__)
    scope = {**vars(sdk), "Literal": typing.Literal}
    for item in stub.body:
        if isinstance(item, ast.Assign) and not item.targets[0].id.startswith("_"):
            name = item.targets[0].id
            assert getattr(sdk, name) == eval(ast.unparse(item.value), scope), name


@pytest.mark.parametrize("name", ("Computer", "App", "Element", "Target", "Observation", "TouchGesture"))
def test_sync_handle_methods_and_defaults_match_declarations(stub, name):
    cls = getattr(sdk, name)
    declaration = next(item for item in stub.body if isinstance(item, ast.ClassDef) and item.name == name)
    methods = [item for item in declaration.body if isinstance(item, ast.FunctionDef)]
    names = {item.name for item in methods}
    declared_fields = {item.target.id for item in declaration.body if isinstance(item, ast.AnnAssign)}
    assert {key for key in vars(cls) if not key.startswith("_") or key in names} == names | declared_fields
    for item in methods:
        member = inspect.getattr_static(cls, item.name)
        is_property = any(
            isinstance(decorator, ast.Name) and decorator.id == "property" for decorator in item.decorator_list
        )
        assert isinstance(member, property) == is_property, (name, item.name)
        is_classmethod = any(
            isinstance(decorator, ast.Name) and decorator.id == "classmethod" for decorator in item.decorator_list
        )
        assert isinstance(member, classmethod) == is_classmethod, (name, item.name)
        method = member.fget if is_property else member
        if is_classmethod:
            method = member.__func__
        assert not inspect.iscoroutinefunction(method), (name, item.name)
        # Computer.app implements its public overloads with a single dispatch signature.
        if name == "Computer" and item.name == "app":
            expected = "(self, selector=None, *, window_title=None, app_class=None)"
        else:
            args = deepcopy(item.args)
            for parameter in ast.walk(args):
                if isinstance(parameter, ast.arg):
                    parameter.annotation = None
            expected = f"({ast.unparse(args)})"
        sig = inspect.signature(method)
        arguments = [parameter.replace(annotation=inspect.Parameter.empty) for parameter in sig.parameters.values()]
        assert str(sig.replace(parameters=arguments, return_annotation=inspect.Signature.empty)) == expected, (
            name,
            item.name,
        )


def test_runtime_return_fields_and_literals_match_public_types(stub):
    # Resolve stub annotations in the real SDK namespace, so aliases and
    # forward references compare as types on each supported Python version.
    scope = {**vars(sdk), "Literal": typing.Literal, "Mapping": Mapping}
    declarations = {item.name: item for item in stub.body if isinstance(item, ast.ClassDef)}
    for name in (
        "Observation",
        "AppInfo",
        "WindowChoice",
        "WindowCatalogue",
        "WindowInfo",
        "ActionResult",
        "PreparationImpact",
        "InputEffect",
        "ActualInputImpact",
        "InputAttempt",
        "InputProgress",
        "ActionImpact",
        "ObservationError",
        "TextPage",
        "ElementMatch",
        "ElementState",
        "ClickOption",
    ):
        actual_type = getattr(sdk, name)
        definitions = [declarations[name]]
        if name == "ActionResult":
            definitions.append(declarations["_ActionReceipt"])
        expected = {
            item.target.id: eval(ast.unparse(item.annotation), scope)
            for item in chain.from_iterable(definition.body for definition in definitions)
            if isinstance(item, ast.AnnAssign)
        }
        fields = typing.get_type_hints(actual_type)
        for field, member in vars(actual_type).items():
            if isinstance(member, property):
                fields[field] = typing.get_type_hints(member.fget)["return"]
        assert fields == expected, name

    assert (sdk.ClickOption().button, sdk.ClickOption().count) == ("left", 1)
    assert not sdk.ElementMatch.__required_keys__
    error = sdk.ComputerUseError({"code": "invalid_request", "effect": "none", "target": "paste", "detail": "invalid"})
    assert {
        field.target.id: getattr(error, field.target.id)
        for field in declarations["ComputerUseError"].body
        if isinstance(field, ast.AnnAssign)
    } == {
        "code": "invalid_request",
        "effect": "none",
        "target": "paste",
        "detail": "invalid",
        "impact": None,
        "action_receipt": None,
        "scope_cleanup": None,
        "observation": None,
        "observation_status": "not_requested",
        "observation_error": None,
        "window_lifecycle": "unknown",
        "choices": (),
    }


def test_mcp_preloaded_namespace():
    # Exercise the real namespace builder without starting the worker or opening a driver.
    handle = object()
    host = object.__new__(Runtime)
    host.computer_factory = lambda: handle
    scope = host.namespace()
    assert {name: value for name, value in scope.items() if not name.startswith("__")} == {
        "computer": handle,
        "ClickOption": sdk.ClickOption,
        "ComputerUseError": sdk.ComputerUseError,
        "print": host.print,
        "print_image": host.print_image,
    }


def test_tool_reference_preserves_class_documentation_and_matches_sdk(stub):
    _, fence, block = DESCRIPTION.partition("## API")[2].partition("```python\n")
    assert fence, "Tools/list must include the documented Python classes"
    source = block.partition("\n```")[0]
    documented = {cls.name: cls for cls in ast.parse(source).body if isinstance(cls, ast.ClassDef)}
    # This is the tool's chosen surface. Other SDK methods may serve embedding hosts.
    pointer = {"click", "scroll", "drag", "gesture"}
    keyboard = {"type_text", "press_key", "paste"}
    methods_by_handle = {
        "Computer": {"document", "list_apps", "list_windows", "show_window", "app", "read", "point", "begin_drag", "watch"}
        | pointer
        | keyboard,
        "App": {"from_app", "element", "close_window", "reopen", "read", "point", "begin_drag", "watch"} | pointer | keyboard,
        "Element": {
            "state_in", "target", "read", "read_text", "click", "activate", "scroll", "select_text",
            "focus", "open_menu", "perform_action",
        }
        | keyboard,
        "Observation": {"read_details"},
        "Frame": {"screen_point", "render"},
        "FrameStream": {"checkpoint", "latest", "wait_changed", "close", "__enter__", "__exit__"},
        "TouchGesture": {"finger", "down", "move_to", "hold", "up", "perform"},
        "DragGesture": {"move_to", "move_and_observe", "status", "release"},
        "VisualIndex": {"element"},
        "VisualElementInfo": {"center"},
        "VisualElement": {"ref", "label", "rect", "confidence", "target", "click", "scroll", "read_text"},
    }
    record_types = {
        "AppInfo", "WindowChoice", "WindowCatalogue", "WindowInfo", "TextPage", "DragState", "DragFeedback",
        "ElementState",
    }
    assert set(documented) == {
        *methods_by_handle, *record_types, "ClickOption", "ElementMatch", "Target", "ActionResult", "ComputerUseError", "VisualRef",
    }
    # Data used to select an app, window or page is documented alongside the callable handles.
    for name in ("ClickOption", "ElementMatch", *record_types):
        expected = next(cls for cls in stub.body if isinstance(cls, ast.ClassDef) and cls.name == name)
        assert ast.unparse(documented[name]) == ast.unparse(expected)
    for name, fields in {
        "Observation": {"text", "screenshot", "source_screenshot", "visual"},
        "ActionResult": {"status", "observation", "observation_status", "window_lifecycle", "choices"},
        "ComputerUseError": {"code", "effect"},
    }.items():
        assert {item.target.id for item in documented[name].body if isinstance(item, ast.AnnAssign)} == fields
    for cls in (item for item in stub.body if isinstance(item, ast.ClassDef) and item.name in methods_by_handle):
        api = [item for item in documented[cls.name].body if isinstance(item, ast.FunctionDef)]
        selected = methods_by_handle[cls.name]
        assert {item.name for item in api} == selected
        expected = [
            ast.unparse(item) for item in cls.body if isinstance(item, ast.FunctionDef) and item.name in selected
        ]
        assert [ast.unparse(item) for item in api] == expected, cls.name


def test_discovery_displays_selectable_rows_and_retains_the_fields():
    directory = Mock()
    directory.applications = AsyncMock(
        return_value={
            "session": "session",
            "stopReasons": [],
            "applications": [
                {"id": "editor", "displayName": "Editor", "isRunning": True},
                {"id": "other", "displayName": "Other", "isRunning": False},
            ],
        }
    )
    refs = ApplicationReferences()
    apps = asyncio.run(ApplicationDiscoveryPipeline(directory, refs, Mock()).run())
    assert [str(app) for app in apps] == ["app=0 'Editor' (running)", "app=1 'Other'"]
    assert dict(apps[0]) == {
        "id": 0, "display_name": "Editor", "is_running": True, "identifier": None, "aliases": (),
        "visible_window_count": None, "window_titles": (),
    }

    directory.window_catalogue = AsyncMock(
        return_value={
            "session": "session",
            "appName": "Editor",
            "observed": {},
            "windows": [
                {"selector": "editor", "window": {"title": "Document"}, "appIsForeground": True},
                {"selector": "editor", "window": {"title": None}, "appIsForeground": None},
            ],
            "stopReasons": ["Listing interrupted."],
        }
    )
    controller = Mock()
    controller.reader.directory = directory
    api = AgentInterfacePipeline(controller, Mock(), Mock())
    api.references = refs
    api._publish_window_catalogue = Mock(return_value={"0": 7, "1": 8})
    choices = asyncio.run(api.list_windows("Editor"))
    assert str(choices).splitlines() == [
        "app=0 window=7 'Document' (foreground app)",
        "app=0 window=8 <untitled> (app foreground unknown)",
        "Listing interrupted.",
    ]
    assert [w.window_ref for w in choices.windows] == [7, 8] and choices.stop_reasons == ("Listing interrupted.",)
    directory.window_catalogue.return_value.update(windows=[], stopReasons=[])
    assert (
        str(asyncio.run(api.list_windows("Editor")))
        == "No visible windows observed for 'Editor'."
    )


@pytest.mark.parametrize("global_allowed", [True, False])
def test_image_caption_offers_the_action_for_its_receiver(monkeypatch, global_allowed):
    from computer_use.protocol.png import PNG
    from computer_use.session.images import register_image

    monkeypatch.setattr(images, "global_input_allowed", lambda: global_allowed)
    monkeypatch.setattr(images, "png_size", lambda _: {"width": 80, "height": 40})
    monkeypatch.setattr("computer_use.session.images.capture_metadata", lambda _: {"id": "native-capture"})
    image = PNG(b"test image")
    register_image(
        image,
        {
            "kind": "window",
            "selector": "Editor",
            "windows": (7,),
            "observed": {"id": "native-observation"},
            "coordinate_windows": lambda: (7,),
        },
        lambda _: "",
    )
    hints = images.image_point_hints(image)
    assert hints.points == ("Image point for window=7: p = computer.app('Editor').point((x, y), window=7)",)
    global_action = ("Global click: computer.click(target=p)",) if global_allowed else ()
    assert hints.actions == ("App click: computer.app('Editor').click(at=p)", *global_action)
    caption = images.image_label(image)
    assert "Window reference: 7" in caption and "80x40" in caption and caption.count("top-left") == 1
    assert "native-capture" not in caption and "native-observation" not in caption
    assert images.image_metadata(image)["id"] == "native-capture"
    register_image(image, {"kind": "desktop"}, lambda _: "")
    assert images.image_point_hints(image).actions == (
        ("Global click: computer.click(target=p)",) if global_allowed else ()
    )


def test_mcp_advertised_tool_contracts_and_reset_result():
    handlers = ComputerUseServer().server.request_handlers
    tools = asyncio.run(handlers[types.ListToolsRequest](types.ListToolsRequest())).root.tools
    use, reset = [tool.model_dump(by_alias=True, exclude_none=True) for tool in tools]
    description = use.pop("description")
    assert description == DESCRIPTION
    assert [line for line in description.splitlines() if line.startswith("## ")] == [
        "## API",
        "## Workflow",
        "## Output and continuation",
        "## Touch on iOS, Android and HarmonyOS",
        "## Dragging with visual feedback",
        "## Visual references",
        "## Using the API",
    ]
    click_help = description.split("def point(self, at: Point) -> Target: ...", 1)[1].split("def click(", 1)[0]
    for phrase in ("App image point or Element", "window forward", "in the same call", "desktop image point"):
        assert phrase in click_help
    for example in (
        "Blocked by:",
        "app.element(",
        "app.point(",
        "app.click(at=p)",
        "computer.click(target=p)",
        "app.press_key(",
        "app.reopen()",
        "deprecated on macOS",
    ):
        assert example in description, example
    assert 'app.read(view="both", allow_foreground=True)' not in description
    assert "Execution stopped by the user (Esc)." not in description
    assert "If the user explicitly asks you to stop" in description
    reset_description = reset.pop("description")
    assert "Python execution session" in reset_description and "completed actions persist" in reset_description
    assert use == {
        "name": "computer_use",
        "inputSchema": {
            "type": "object",
            "required": ["code"],
            "additionalProperties": False,
            "properties": {
                "title": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 200,
                    "description": "A short description of this call's intended operation, in the user's language.",
                },
                "code": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 65536,
                    "description": (
                        "Synchronous Python code. The tool automatically displays read results, "
                        "images and action receipts."
                    ),
                },
            },
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True},
    }
    assert reset == {
        "name": "computer_use_reset",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    }
    request = types.CallToolRequest(params=types.CallToolRequestParams(name=reset["name"], arguments={}))
    response = asyncio.run(handlers[types.CallToolRequest](request)).root
    assert response.model_dump(by_alias=True, exclude_none=True) == {
        "content": [{"type": "text", "text": "Execution session: inactive. Capture streams: inactive."}],
        "isError": False,
    }
