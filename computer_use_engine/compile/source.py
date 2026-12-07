# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Inspect experience source without importing it; track the public methods affected by an edit."""

import ast
import hashlib
from copy import copy
from pathlib import Path

from computer_use import App
from computer_use.protocol.element_path import element_path


def digest(source):
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


class Definition:
    def __init__(self, source):
        self.tree = ast.parse(source)
        classes = []
        for node in self.tree.body:
            if isinstance(node, ast.ClassDef) and any(
                isinstance(base, ast.Name) and base.id == "App" for base in node.bases
            ):
                classes.append(node)
        if len(classes) != 1:
            raise ValueError("Define one application class inheriting from App")
        self.cls = classes[0]
        self.methods = {node.name: node for node in self.cls.body if isinstance(node, ast.FunctionDef)}
        self.public = {name for name in self.methods if not name.startswith("_")}
        for node in self.cls.body:
            names = (
                {node.name}
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                else {
                    child.id
                    for child in ast.walk(node)
                    if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store)
                }
            )
            for name in names:
                if hasattr(App, name):
                    raise ValueError(f"{name} is reserved by the SDK App")
            if isinstance(node, ast.AsyncFunctionDef):
                raise TypeError("Experience methods use the synchronous App SDK")
        constants = {}
        for node in self.cls.body:
            if isinstance(node, ast.Assign):
                constants.update({target.id: node.value for target in node.targets if isinstance(target, ast.Name)})
        for name, method in self.methods.items():
            positional = [*method.args.posonlyargs, *method.args.args]
            if name in self.public:
                descriptors = {ast.unparse(dec).split(".")[-1] for dec in method.decorator_list}
                if not positional or descriptors & {"staticmethod", "classmethod", "property"}:
                    raise ValueError(f"Public experience method {name} must be a synchronous instance method")
            if positional:
                self._check_references(method, positional[0].arg, constants)

    @staticmethod
    def _check_references(method, receiver, constants):
        def literal(node):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == receiver:
                node = constants.get(node.attr)
            try:
                return ast.literal_eval(node)
            except (ValueError, TypeError):
                return None

        for call in ast.walk(method):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                continue
            owner = call.func.value
            if not isinstance(owner, ast.Name) or owner.id != receiver or not hasattr(App, call.func.attr):
                continue
            keywords = {key.arg: key.value for key in call.keywords}
            window = call.args[0] if call.func.attr == "close_window" and call.args else keywords.get("window")
            if isinstance(literal(window), int):
                raise ValueError("Resolve this observation’s window at runtime")  # noqa: TRY004
            if call.func.attr == "element":
                target = literal(call.args[0] if call.args else keywords.get("target"))
                if isinstance(target, int):
                    raise ValueError(
                        "Use a named control path in experience source; element IDs belong to one observation"
                    )
                if isinstance(target, list):
                    element_path(target)

    def catalog(self):
        rows = []
        for name, node in self.methods.items():
            if name not in self.public:
                continue
            args = ast.arguments(**{field: getattr(node.args, field) for field in node.args._fields})
            if args.posonlyargs:
                args.posonlyargs = args.posonlyargs[1:]
            elif args.args:
                args.args = args.args[1:]
            signature = f"{name}({ast.unparse(args)})"
            if node.returns:
                signature += f" -> {ast.unparse(node.returns)}"
            rows.append(
                {"name": name, "signature": signature, "summary": (ast.get_docstring(node) or "").split("\n\n", 1)[0]}
            )
        return rows

    def affected(self, previous):
        if previous is None:
            return self.public.copy()

        def shared(definition):
            header = copy(definition.cls)
            header.body = [node for node in definition.cls.body if not isinstance(node, ast.FunctionDef)]
            return [ast.dump(header), *(ast.dump(node) for node in definition.tree.body if node is not definition.cls)]

        if shared(self) != shared(previous):
            return self.public.copy()
        before = {name: ast.dump(node) for name, node in previous.methods.items()}
        after = {name: ast.dump(node) for name, node in self.methods.items()}
        changed = {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
        if not changed:
            return set()

        def uses_changed_method(method):
            for ref in ast.walk(method):
                if isinstance(ref, ast.Attribute) and ref.attr in changed:
                    return True
                if isinstance(ref, ast.Name) and ref.id in {"getattr", "vars", "eval"}:
                    return True
            return False

        while True:
            callers = {name for name, node in self.methods.items() if name not in changed and uses_changed_method(node)}
            if not callers:
                return self.public & changed
            changed.update(callers)

    def load(self, source, revision):
        filename = f"<computer-use-experience:{revision}>"
        namespace = {"__name__": f"experience_{revision}", "__file__": filename}
        exec(compile(source, filename, "exec", dont_inherit=True), namespace)  # noqa: S102
        cls = namespace.get(self.cls.name)
        if not isinstance(cls, type) or not issubclass(cls, App):
            raise TypeError("The published class must inherit from App")
        return cls


def checked_source(path: Path, revision: str):
    source = path.read_bytes().decode("utf-8")
    if digest(source) != revision:
        raise ValueError("Experience source differs from the verified revision")
    return source
