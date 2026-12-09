# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Inspect a Linux text editor's native click evidence without dispatching input.

Run in the target Linux desktop session with the Linux adapter on PYTHONPATH.
Use --window-title to identify one open window with one visible editable text
area. The probe records provider facts and hit paths without changing focus.
"""

import argparse
import json
import sys
import time
from pathlib import Path
from threading import Event


def inspect_editor(window_title):
    from computer_use_linux.contracts.protocol import Request
    from computer_use_linux.runtime.native import NativeExecution
    from computer_use_linux.runtime.native_backend import NativeBackend

    stop = Event()
    backend = NativeBackend(True, stop)
    native = NativeExecution(backend, "editor-click-probe")
    try:
        ctx = Request(time.monotonic() + 45, stop, pump=backend.pump)
        ax = backend.ax
        ax.begin(ctx)
        _, members, _, _ = native.directory.discover(ctx, include_installations=False)
        surfaces = []
        for app, windows in members.items():
            if any(window_title in item.window.title for item in windows):
                surfaces.extend(
                    row for row in native.directory.read(app, ctx)["surfaces"]
                    if window_title in row["title"] and row["node"]
                )
        if len(surfaces) != 1:
            raise RuntimeError(f"Expected one matching window, found {len(surfaces)}")
        surface = surfaces[0]
        root = native.store.get(surface["node"], surface["surface"]).obj

        def description(obj):
            if obj is None:
                return None
            return {
                "native_key": str(ax.native_key(obj)),
                "role": ax.call(ax.atspi.Accessible.get_role_name, obj),
            }

        editors, stack, seen = [], [root], set()
        while stack:
            ctx.check()
            obj = stack.pop()
            key = ax.native_key(obj)
            if key in seen:
                continue
            seen.add(key)
            states = ax.call(ax.atspi.Accessible.get_state_set, obj)
            interfaces = ax.call(ax.atspi.Accessible.get_interfaces, obj)
            if (
                "Text" in interfaces
                and states.contains(ax.atspi.StateType.EDITABLE)
                and states.contains(ax.atspi.StateType.SHOWING)
            ):
                editors.append(obj)
            if len(seen) > 1000:
                raise RuntimeError("Accessibility tree exceeded the bounded probe scope")
            stack.extend(ax.children(obj, 128, []))
        if len(editors) != 1:
            raise RuntimeError(f"Expected one editable text target, found {len(editors)}")
        obj = editors[0]
        target = {
            "session": native.session,
            "instance": surface["instance"],
            "rootWindow": surface["window"],
            "surface": surface["surface"],
            "node": native.store.keep(surface["surface"], obj),
            "capture": None,
        }
        pointer = native.element_pointer
        call = pointer.target.call
        result = {
            "target": description(obj), "input_dispatched": False, "samples": [],
            "desktop": {
                "type": type(backend.desktop).__name__,
                "session_type": backend.desktop.session_type,
                "can_input": backend.desktop.can_input,
                "notes": backend.desktop.notes,
                "capabilities": native.capabilities,
            },
        }

        def sampled_call(interface, method, current, *args):
            watched = method in ("get_extents", "get_accessible_at_point", "contains")
            row = {"method": method, "object": description(current)} if watched else None
            if watched and method in ("get_accessible_at_point", "contains"):
                row["point"] = list(args[:2])
            try:
                value = call(interface, method, current, *args)
            except Exception as error:
                if row is not None:
                    row["error"] = {"code": getattr(error, "code", None), "detail": str(error)}
                raise
            else:
                if row is not None:
                    if method == "get_accessible_at_point":
                        row["hit"] = description(value)
                    elif method == "get_extents":
                        row["bounds"] = None if value is None else {
                            key: getattr(value, key) for key in ("x", "y", "width", "height")
                        }
                    else:
                        row["contains"] = value
                return value
            finally:
                if row is not None:
                    result["samples"].append(row)

        pointer.target.call = sampled_call
        geometry = pointer._gesture_geometry  # Diagnostic wrapper; no geometry decisions are replaced.

        def sampled_geometry(*args, **kwargs):
            try:
                value = geometry(*args, **kwargs)
            except Exception as error:
                result["geometry_error"] = {"code": getattr(error, "code", None), "detail": str(error)}
                raise
            result["geometry"] = {"points": value[0], "frame": value[1], "hit": description(value[2])}
            return value

        pointer._gesture_geometry = sampled_geometry
        read = pointer.read_target(target, (), ctx)
        result["states"] = {
            key: read.states.contains(getattr(ax.atspi.StateType, key))
            for key in ("ENABLED", "SENSITIVE", "VISIBLE", "SHOWING", "FOCUSABLE", "FOCUSED", "EDITABLE")
        }
        result["interfaces"] = list(read.interfaces)
        result["caret_offset"] = ax.call(ax.atspi.Text.get_caret_offset, obj)
        result["window"] = {
            "mapped": read.native.mapped,
            "override_redirect": read.native.override_redirect,
            "rect": read.native.rect,
            "root": description(read.native.accessible),
        }
        ancestry, current, ancestors, center = [], obj, set(), None
        while current is not None and len(ancestry) < 32:
            key = ax.native_key(current)
            if key in ancestors:
                break
            ancestors.add(key)
            row = description(current)
            interfaces = call("Accessible", "get_interfaces", current)
            row["interfaces"] = list(interfaces)
            states = call("Accessible", "get_state_set", current)
            row["showing"] = states.contains(ax.atspi.StateType.SHOWING)
            row["selected"] = states.contains(ax.atspi.StateType.SELECTED)
            if "Component" in interfaces:
                rect = call("Component", "get_extents", current, ax.atspi.CoordType.SCREEN)
                row["bounds"] = {key: getattr(rect, key) for key in ("x", "y", "width", "height")}
                if center is None:
                    center = (rect.x + rect.width // 2, rect.y + rect.height // 2)
                row["center_contains"] = call("Component", "contains", current, *center, ax.atspi.CoordType.SCREEN)
                row["center_hit"] = description(
                    call("Component", "get_accessible_at_point", current, *center, ax.atspi.CoordType.SCREEN)
                )
            if "Selection" in interfaces:
                count = call("Selection", "get_n_selected_children", current)
                row["selected_children"] = [
                    description(call("Selection", "get_selected_child", current, i)) for i in range(min(count, 8))
                ]
            ancestry.append(row)
            if key == ax.native_key(root):
                break
            current = call("Accessible", "get_parent", current)
        result["ancestry"] = ancestry
        opened = native.perform(
            "begin",
            {
                "mode": "write", "target": target, "intent": {"kind": "click", "parameters": {}},
                "clickContract": "v3", "actionIntentOffers": "v1",
            },
            ctx,
        )
        operation = opened["operation"]
        try:
            result["inspection"] = native.perform(
                "inspect", {"operation": operation, "target": target, "query": {"kind": "inputContext", "within": []}},
                ctx,
            )
        finally:
            native.perform("finish", {"operation": operation}, ctx)
        return result
    finally:
        native.close()
        backend.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window-title", required=True, help="Title substring identifying the editor window")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = inspect_editor(args.window_title)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sys.stdout.write(f"Native click evidence written to {args.output}; no input dispatched.\n")


if __name__ == "__main__":
    main()
