# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Recognize one built-in click request. Never execute model code on the constrained path."""

import ast

from computer_use.client.computer import App, Computer, Element
from computer_use.interaction.write.background_click import BackgroundClick, defer_click

CAPABILITY = "computer-use-background-click"


def request(code):
    """Accept only a single literal, already referenced element. Execution rechecks the selected mechanism."""
    if not isinstance(code, str):
        return None
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return None
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Expr):
        return None
    action = tree.body[0].value
    if not _call(action, "click", 0):
        return None
    element = action.func.value
    if not _call(element, "element", 1) or not isinstance(element.args[0], ast.Constant):
        return None
    ref = element.args[0].value
    if type(ref) is not int or ref <= 0:
        return None
    app = element.func.value
    if isinstance(app, ast.Name):
        return (app.id, None, ref)
    if (
        _call(app, "app", 1) and isinstance(app.func.value, ast.Name) and app.func.value.id == "computer"
        and isinstance(app.args[0], ast.Constant) and isinstance(app.args[0].value, str)
    ):
        return (None, app.args[0].value, ref)
    return None


def _call(expr, method, count):
    return (
        isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute) and expr.func.attr == method
        and len(expr.args) == count and not expr.keywords
    )


def execute(code, namespace, computer, run):
    """Resolve an existing handle in the original session; do not launch or activate an app."""
    descriptor = request(code)
    if descriptor is None or type(computer) is not Computer or namespace.get("computer") is not computer:
        raise defer_click()
    name, selector, ref = descriptor
    controller = computer._controller
    if controller.input_mode != "default" or controller.port.policy.allow_global_input:
        raise defer_click()
    if name is None:
        app = computer._apps.get(("selector", selector, App))
    else:
        app = namespace.get(name)
    if type(app) is not App or app._controller is not controller or app._window_title is not None:
        raise defer_click()
    running = app._executor.call(lambda: controller.state(app).running)
    if running is None:
        raise defer_click()
    element = App.element(app, ref)
    if type(element) is not Element:
        raise defer_click()
    guard = BackgroundClick(element._snapshot["binding"])
    catalogue = app._executor.run(lambda: controller.reader.directory.window_catalogue(running.name))
    guard.verify_owner(catalogue, running.application)
    with guard.confined():
        try:
            Element.click(element)
        finally:
            if guard.attempted:
                run["backgroundClick"] = "attempted"
