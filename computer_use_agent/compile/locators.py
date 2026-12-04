# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Validate named SDK paths in generated functions and again with actual invocation values."""

import ast

from computer_use.protocol.element_path import element_path
from computer_use.protocol.validation import validate_text

_UNKNOWN = object()
_COMPUTER = object()
_DYNAMIC_NAME = "__compile_dynamic_name__"


def _walk(node):
    # Visit assignments and their uses in source order, including calls nested in control flow.
    yield node
    for child in ast.iter_child_nodes(node):
        yield from _walk(child)


def _value(node, bindings):
    if isinstance(node, ast.Name):
        return bindings.get(node.id, _UNKNOWN)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.List):
        items = [_value(item, bindings) for item in node.elts]
        return [_DYNAMIC_NAME if item is _UNKNOWN else item for item in items]
    if isinstance(node, ast.Dict):
        result = {}
        for key, value in zip(node.keys, node.values):
            if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                return _UNKNOWN
            item = _value(value, bindings)
            # A computed label is fine inside an explicit named path. Its runtime value must still be a string.
            result[key.value] = _DYNAMIC_NAME if key.value == "name" and item is _UNKNOWN else item
        return result
    return _UNKNOWN


def named_path(path):
    try:
        segments = element_path(path)
    except ValueError as error:
        raise ValueError(f"Invalid semantic element path: {error}") from error
    if not any("name" in segment or "identifier" in segment for segment in segments):
        raise ValueError("Anchor the semantic element path with a control name or stable identifier")
    return segments


def _check_typed_literals(node):
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        _check_typed_literals(node.left)
        _check_typed_literals(node.right)
    elif isinstance(node, ast.JoinedStr):
        for item in node.values:
            _check_typed_literals(item)
    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            validate_text(node.value)
        except ValueError as error:
            raise ValueError(
                "type_text requires single-line text; use press_key for a newline or paste for a block"
            ) from error


def _frozen_choice(segments, recorded):
    if segments[-1].get("name") != recorded[-1].get("name"):
        return False
    # A same-named button or a path under a different parent can legitimately be fixed.
    return all(
        all(segment.get(key, value) == value for key, value in observed.items())
        for segment, observed in zip(reversed(segments), reversed(recorded))
    )


def validate_program(tree, method, inputs, *, choices=()):
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    constants = {
        target.id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
    }

    def inspect(function, arguments, active):
        bindings = {**constants, **arguments}
        for node in _walk(function):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name):
                        bindings[target.id] = _value(node.value, bindings)
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Name) and node.func.id in functions and node.func.id not in active:
                helper = functions[node.func.id]
                pairs = [
                    (arg.arg, value) for arg, value in zip([*helper.args.posonlyargs, *helper.args.args], node.args)
                ]
                pairs.extend((kw.arg, kw.value) for kw in node.keywords)
                inspect(helper, {key: _value(value, bindings) for key, value in pairs}, active | {helper.name})
            if not isinstance(node.func, ast.Attribute):
                continue
            name = node.func.attr
            on_computer = isinstance(node.func.value, ast.Name) and bindings.get(node.func.value.id) is _COMPUTER
            if (
                name in {"point", "drag"}
                or any(kw.arg == "at" for kw in node.keywords)
                or on_computer
                and name in {"click", "scroll", "press_key", "type_text", "paste"}
            ):
                raise ValueError("Address the control through a named semantic element path")
            if name == "read" and any(kw.arg == "element" for kw in node.keywords):
                raise ValueError("Read the control via app.element(path, fresh=True).read()")
            if name == "type_text":
                _check_typed_literals(
                    node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "text"), None)
                )
            if name == "element":
                arg = (
                    node.args[0] if node.args else next((kw.value for kw in node.keywords if kw.arg == "target"), None)
                )
                segments = named_path(_value(arg, bindings))
                if any(_frozen_choice(segments, path) for path in choices):
                    raise ValueError(
                        "Build the selected option's path with its current input, not the demonstration value"
                    )

    inspect(functions[method], {"computer": _COMPUTER, **dict.fromkeys(inputs, _UNKNOWN)}, {method})
