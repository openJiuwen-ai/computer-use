"""Parse the shared line, JSON and native tool action contract."""

import json
import re
from dataclasses import dataclass


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate key")
    return obj


_OPEN = "<｜｜DSML｜｜ calls>"


_CLOSE = "</｜｜DSML｜｜ calls>"


_INVOKE = re.compile(r'<｜｜DSML｜｜ invoke name="([^"]+)">(.*?)</｜｜DSML｜｜ invoke>', re.DOTALL)


def desktop_keyword(line):
    """Accept explicit parameter names only in plain desktop commands."""
    # Preserve the original receipt even when the provider omits a parameter
    # opener. A single bare search term is unambiguous for read-only queries.
    block = line.strip()
    if block.startswith(_OPEN) and block.endswith(_CLOSE):
        call = _INVOKE.fullmatch(block[len(_OPEN) : -len(_CLOSE)].strip())
        if call and call[1] in {"list_apps", "list_windows"}:
            term = call[2].strip().removesuffix("</｜｜DSML｜｜ parameter>").strip()
            if re.fullmatch(r"[\w.@:+-][\w .@:+-]*", term):
                return {"op": call[1], "query": term}
    window = re.fullmatch(
        r'(?i:open)[ \t]+(?:(?:app[ \t]+)?("(?:[^"\\]|\\.)+")[ \t]+)?window=([0-9]+)',
        line.strip(),
    )
    if window:
        cmd = {"op": "open", "window": int(window[2])}
        if window[1]:
            cmd["app"] = json.loads(window[1])
        return cmd
    query = re.fullmatch(r'(?i:(list_apps|list_windows))[ \t]+query=(".*)', line.strip())
    if query:
        return {"op": query[1].lower(), "query": json.loads(query[2]).strip()}
    match = re.fullmatch(r"(?i:open)[ \t]+app[ \t]+(.+)", line.strip())
    if not match:
        return None
    name = match[1]
    if name.startswith('"'):
        value = json.loads(name)
        if not value.strip():
            raise ValueError("open requires one nonempty quoted name or identifier")
        return {"op": "open", "app": value.strip()}
    # An unquoted name can itself start with "app". Match the full name first.
    return {"op": "open", "app": line.strip().split(None, 1)[1], "alternate": name}


def plain_command(line):
    """One line, no shell or expression evaluation. Quoted arguments use JSON."""
    parts = re.split(r"[ \t]", line.lstrip().rstrip("\r"), maxsplit=1)
    op = parts[0].lower()
    arg = parts[1] if len(parts) > 1 else ""
    if op in {"paste_result", "overwrite_with_result"}:
        op = op.upper()
    if op == "type":
        return [op, json.loads(arg) if arg.startswith('"') else arg]
    arg = arg.strip()
    if not arg:
        return [op]
    if op == "wait":
        return [op, int(arg)]
    if op == "key" and arg.lower().startswith("chord "):
        # "chord" can precede an explicit key combination. A missing modifier
        # cannot be inferred from a string such as "chord+s".
        arg = arg.split(" ", 1)[1].strip()
    if op in {"click", "double", "scroll"}:
        if arg.startswith(("[", '"')):
            target, end = json.JSONDecoder().raw_decode(arg)
            extra = arg[end:].strip()
            if extra and extra not in {"left", "right", "middle", "up", "down"}:
                raise ValueError("unrecognized pointer argument")
        else:
            name, _, tail = arg.rpartition(" ")
            buttons = {"left", "right", "middle"} if op != "scroll" else {"up", "down", "left", "right"}
            target, extra = (name.strip(), tail) if name and tail in buttons else (arg, "")
            if target.isdecimal():
                target = int(target)
        return [op, target, extra] if extra else [op, target]
    return [op, json.loads(arg) if arg.startswith('"') else arg]


def positional(row, *, single_key=False, seen=False):
    """Map named tool parameters to the same ordered inputs as the JSON arrays."""
    if not isinstance(row, dict):
        return row
    fields = dict(row)
    if seen:
        fields.pop("seen", None)
        # Some public replies use named arguments instead of positional arrays.
        # Only normalize forms that completely specify the same single tool.
        if set(fields) == {"type", "text"} and fields["type"] == "text":
            return ["type", fields["text"]]
        if set(fields) == {"scroll", "direction"}:
            return ["scroll", fields["scroll"], fields["direction"]]
        if len(fields) == 1 and next(iter(fields)) in ("click", "double"):
            name, target = next(iter(fields.items()))
            if isinstance(target, list) and len(target) == 1 and type(target[0]) is int:
                return [name, target[0]]
        if set(fields) == {"scroll"} and isinstance(fields["scroll"], list):
            items = fields["scroll"]
            if len(items) == 2:
                return ["scroll", *items]
            if len(items) == 3 and all(type(n) in {int, float} for n in items[:2]):
                return ["scroll", items[:2], items[2]]
    op = fields.pop("op", None)
    if not isinstance(op, str):
        if single_key and len(row) == 1:
            name, value = next(iter(row.items()))
            if name in {
                "key",
                "type",
                "click",
                "double",
                "wait",
                "open",
                "list_apps",
                "list_windows",
                "help",
                "done",
                "finish",
            }:
                return [name, value]
        return row
    args = [op]
    if single_key and op in {"done", "help", "finish"}:
        # Public working notes sometimes accompany the answer. They stay in
        # the conversation, but are not part of the user's reply.
        fields.pop("facts", None)
    if op in ("click", "double", "scroll"):
        if "x" in fields and "y" in fields:
            args.append([fields.pop("x"), fields.pop("y")])
        elif "target" in fields or "ref" in fields:
            args.append(fields.pop("target" if "target" in fields else "ref"))
        else:
            return row
        key = "direction" if op == "scroll" else "button"
        if key in fields:
            args.append(fields.pop(key))
    elif fields:
        keys = {
            "open": ("app", "application", "application name or bundle ID", "name"),
            "list_apps": ("query", "app"),
            "list_windows": ("query", "app"),
            "key": ("key", "keys") if seen else ("key",),
            "type": ("text",),
            "wait": ("ms", "duration_ms"),
            "help": ("report",),
            "done": ("report", "result", "answer"),
            "finish": ("report", "result", "answer"),
        }
        for key in keys.get(op, ()):
            if key in fields:
                args.append(fields.pop(key))
                break
    return row if fields else args


def commands(msg):
    calls = msg.get("tool_calls", [])
    if len(calls) == 1 and calls[0]["function"]["name"] == "operate":
        args = json.loads(calls[0]["function"]["arguments"])
        rows = args.get("commands") if isinstance(args, dict) else None
        if (
            not isinstance(rows, list)
            or not rows
            or set(args) != {"commands"}
            or not all(isinstance(row, str) and row.strip() for row in rows)
        ):
            raise ValueError("operate expects a nonempty array of command strings. Nothing sent.")
        return rows
    return None


CATALOG_OPS = {"list_apps", "list_windows"}


RESULT_OPS = {"PASTE_RESULT", "OVERWRITE_WITH_RESULT"}


ARGS = {
    "click": ("ref",),
    "double": ("ref",),
    "key": ("key",),
    "type": ("text",),
    "scroll": ("ref", "direction"),
    "wait": (),
    "help": ("report",),
    "done": ("report",),
}


@dataclass(frozen=True)
class Configuration:
    interaction: str
    observation: str


def configuration(scope, *, observation="hybrid"):
    return Configuration(scope, observation)


def parse(line, cfg):
    if not line.strip():
        raise ValueError("invalid line size")
    if cfg.observation != "ax" and line.strip().split(maxsplit=1)[:1] == ["click_xy"]:
        point = re.fullmatch(r"click_xy[ \t]+([0-9]+)[ \t]+([0-9]+)", line.strip())
        if not point:
            raise ValueError("expected click_xy x y with two integer image pixels")
        return {"op": "click", "ref": {"pixel": [int(point[1]), int(point[2])]}}

    plain = not line.lstrip().startswith(("[", "{"))
    if not plain:
        row = json.loads(line, object_pairs_hook=unique)
        if (
            isinstance(row, dict)
            and set(row) == {"cmd"}
            and isinstance(row["cmd"], str)
            and len(row["cmd"].splitlines()) == 1
        ):
            line, plain = row["cmd"], True
    if plain:
        if cfg.interaction == "desktop":
            alternate = desktop_keyword(line)
            if alternate is not None:
                return alternate
        row = plain_command(line)
    if (
        isinstance(row, dict)
        and row.get("op") == "act"
        and "actions" not in row
        and isinstance(row.get("facts"), dict)
        and "actions" in row["facts"]
    ):
        raise ValueError("Move facts.actions to a top-level actions array beside op and facts.")
    row = positional(row, single_key=True, seen=True)
    if cfg.interaction == "window" and row == ["focus_window"]:
        return {"op": "focus_window"}
    if isinstance(row, list) and len(row) == 2 and row[0] in ("done", "help"):
        return {"op": row[0]}
    if isinstance(row, list) and row[:1] == ["finish"]:
        row = ["done", *row[1:]]
    if isinstance(row, list) and row and isinstance(row[0], str):
        if row[0].upper() in RESULT_OPS:
            row[0] = row[0].upper()
        if len(row) == 1 and row[0] in RESULT_OPS:
            return {"op": row[0]}
        if row[0] == "wait" and len(row) == 2:
            if type(row[1]) is not int or row[1] < 0:
                raise ValueError("expected nonnegative milliseconds")
            return {"op": "wait", "ms": row[1]}
    # Accept equivalent single-query forms produced by chat models.
    if cfg.interaction == "desktop":
        if isinstance(row, list) and len(row) == 1 and isinstance(row[0], list):
            row = row[0]
        if isinstance(row, dict) and isinstance(row.get("op"), str) and row["op"] in CATALOG_OPS:
            if set(row) == {"op"}:
                row = [row["op"]]
            elif set(row) in ({"op", "query"}, {"op", "app"}):
                row = [row["op"], row.get("query", row.get("app"))]
    if (
        cfg.interaction == "desktop"
        and isinstance(row, list)
        and row
        and isinstance(row[0], str)
        and row[0] in CATALOG_OPS
    ):
        if len(row) == 1:
            return {"op": row[0]}
        if len(row) == 2 and isinstance(row[1], str):
            return {"op": row[0], "query": row[1].strip()}
        raise ValueError(f"{row[0]} accepts an optional application search string")
    if cfg.interaction == "desktop" and isinstance(row, list) and row[:1] == ["open"]:
        if len(row) != 2 or not isinstance(row[1], str) or not row[1].strip():
            raise ValueError("expected an application name")
        if re.fullmatch(r"window=[0-9]+", row[1].strip()):
            return {"op": "open", "window": int(row[1].split("=")[1])}
        return {"op": "open", "app": row[1].strip()}

    if not (isinstance(row, list) and row and isinstance(row[0], str) and row[0] in ARGS):
        raise ValueError("invalid action")
    op = row[0]
    if op in {"click", "double", "scroll"}:
        args = row[1:]
        extra = {}
        if op == "scroll":
            if not args or not isinstance(args[-1], str):
                raise ValueError("expected scroll direction after target")
            extra["direction"] = args.pop()
        elif len(args) > 1 and args[-1] in ("left", "right", "middle"):
            extra["button"] = args.pop()
        ref = args[0] if len(args) == 1 else args
        if cfg.observation != "ax" and isinstance(ref, list):
            raise ValueError("use click_xy x y for screenshot pixels")
        if isinstance(ref, list) and ref and type(ref[0]) is int:
            if len(ref) == 1:
                ref = ref[0]
            elif (len(ref) >= 3 and isinstance(ref[1], str)) or (len(ref) == 4 and all(type(v) is int for v in ref)):
                # A copied row or xywh can be resolved against the same
                # observation as a numeric reference, never a later read.
                return {"op": op, "ref": ref, **extra}
        if (
            (isinstance(ref, str) and ref.strip())
            or type(ref) is int
            or (isinstance(ref, list) and len(ref) == 2 and all(type(n) is int for n in ref))
        ):
            return {"op": op, "ref": ref, **extra}
        raise ValueError("expected a control reference, visible label or [x,y] point")

    if op in {"help", "done"} and len(row) == 1:
        return {"op": op}
    if len(row) != len(ARGS[op]) + 1:
        raise ValueError("wrong argument count")
    cmd = {"op": op}
    for field, val in zip(ARGS[op], row[1:], strict=True):
        if field == "text":
            if not isinstance(val, str) or not val or "\0" in val:
                raise ValueError("expected literal, nonempty text without NUL")
        elif not isinstance(val, str) or not val.strip() or "\0" in val:
            raise ValueError("expected a key or chord" if field == "key" else "bad field")
        cmd[field] = val
    return cmd
