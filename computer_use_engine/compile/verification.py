# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Execute a candidate once and independently observe the result, including across CLI processes."""

import ast
import hashlib
import json
from copy import deepcopy

from computer_use import App, Computer, ComputerUseError
from computer_use.errors import confirmed_no_requested_input
from computer_use.session.events import listen_to_actions, listen_to_reads

from .source import Definition, digest
from .store import check_receiver, read_json
from .workspace import editable_source, journal_path, locked, write_json


def _return_record(value):
    try:
        displayed = json.loads(json.dumps(value, default=str))
    except (TypeError, ValueError, OverflowError):
        displayed = repr(value)
    record = {"returned": displayed}
    # A failed postcondition can be rechecked in a new interpreter. Literal data keeps Python
    # types such as tuple/bytes without importing or deserializing executable objects.
    representation = repr(value)
    try:
        restored = ast.literal_eval(representation)
    except (SyntaxError, ValueError, TypeError, RecursionError):
        return record
    if type(restored) is type(value) and restored == value:
        record["return_literal"] = representation
    return record


def _observe(check, base, value, args, observations, output):
    with listen_to_reads(observations.append):
        if output is None:
            observed = check(base, value, args)
        else:
            data = output.read_bytes()
            observations.append({"file": str(output.resolve()), "sha256": hashlib.sha256(data).hexdigest()})
            observed = check(base, value, args, output=data)
    if not observations:
        raise ValueError("Missing independent observation. Read the target with the SDK or check a file with --output.")
    if observed is False:
        raise ValueError("The independent check returned False")
    return observed


def _execute(entry, candidate, method, args, persist):
    def progress(receipt):
        entry["action_receipts"] = entry.get("action_receipts", 0) + 1
        entry["last_action"] = {key: receipt[key] for key in ("status", "target", "scope_cleanup") if key in receipt}
        persist()

    entry["phase"] = "execution"
    persist()
    try:
        with listen_to_actions(progress):
            value = getattr(candidate, method)(**args)
    except ComputerUseError as error:
        entry["error_effect"] = error.effect
        if error.effect != "none" and not confirmed_no_requested_input(error.impact):
            entry["input_uncertain"] = True
        raise
    except BaseException as error:
        if not isinstance(error, Exception):
            entry["input_uncertain"] = True
        raise
    entry["phase"] = "check"
    entry.update(_return_record(value))
    persist()
    return value


def _next_example(rows, args, rerun):
    encoded = json.dumps(args, sort_keys=True, allow_nan=False)
    last = next((row for row in reversed(rows) if json.dumps(row["args"], sort_keys=True) == encoded), None)
    if last and last["status"] != "verified" and not rerun:
        if "return_literal" in last:
            fields = ("execution", "return_literal", "returned", "receiver_app", "action_receipts", "last_action")
            return {key: last[key] for key in fields if key in last}
        interrupted = last["phase"] == "execution" and last["status"] == "unfinished"
        possible_input = last.get("action_receipts") or last.get("input_uncertain")
        if last["phase"] == "check" or interrupted or possible_input:
            raise ValueError("Inspect the previous execution's effects before using --rerun for a new example")
    return {"execution": max((row["execution"] for row in rows), default=0) + 1}


def _report_failure(entry, error):
    fields = (
        "method",
        "revision",
        "phase",
        "execution",
        "action_receipts",
        "last_action",
        "input_uncertain",
        "error_effect",
    )
    progress = {name: entry[name] for name in fields if name in entry}
    if entry["phase"] == "check" and "return_literal" in entry:
        progress["hint"] = "Candidate already returned. Repeat verify with the corrected check for that execution."
    elif entry.get("action_receipts") or entry.get("input_uncertain") or entry["phase"] == "check":
        progress["hint"] = "Inspect the target before explicitly starting another execution with --rerun."
    if "hint" in progress:
        error.add_note(progress["hint"])
    error.experience_verification = progress


def verify(library, key, method, args, check_file, *, output=None, rerun=False):
    if not isinstance(args, dict):
        raise TypeError("Pass the candidate's named arguments as a JSON object")
    check_source = check_file.read_bytes()
    hooks = {"__name__": "__compile_check__", "__file__": str(check_file.resolve())}
    exec(compile(check_source, str(check_file), "exec", dont_inherit=True), hooks)  # noqa: S102
    check, select = hooks.get("check"), hooks.get("select_app")
    if not callable(check) or (select is not None and not callable(select)):
        raise ValueError("Define check(app, result, args) and optionally select_app(computer) in the check file")
    with locked(library.app_directory(key)):
        path, card = editable_source(library, key)
        source = path.read_bytes().decode("utf-8")
        revision = digest(source)
        definition = Definition(source)
        if method not in definition.public:
            raise ValueError(f"No public method {method} in {path}")
        log = journal_path(path, revision, card.get("revision"))
        history = read_json(log) if log.exists() else {}
        rows = history.setdefault(method, [])
        entry = {
            **_next_example(rows, args, rerun),
            "revision": revision,
            "method": method,
            "args": args,
            "status": "unfinished",
            "phase": "selection",
            "observations": [],
            "fresh_session": True,
            "check": check_source.decode("utf-8"),
        }
        rows.append(entry)

        def persist():
            write_json(log, history)

        persist()
        try:
            with Computer() as session:
                base = select(session) if select else session.app(key, app_class=App)
                # The verifier and candidate must see the same unwrapped handle in this fresh SDK session.
                # pylint: disable-next=unidiomatic-typecheck,protected-access
                if type(base) is not App or base._controller is not session._controller:
                    raise ValueError("select_app must return a base App from the supplied verification session")
                receiver = check_receiver(base, key)
                if receiver:
                    entry["receiver_app"] = receiver
                if "return_literal" in entry:
                    entry["phase"] = "check"
                    value = ast.literal_eval(entry["return_literal"])
                else:
                    cls = definition.load(source, revision)
                    value = _execute(entry, cls.from_app(base), method, deepcopy(args), persist)
                observed = _observe(check, base, value, deepcopy(args), entry["observations"], output)
            entry.update(status="verified", observed=json.loads(json.dumps(observed, default=str)))
        except BaseException as error:
            entry.update(status="failed", error=f"{type(error).__name__}: {error}")
            _report_failure(entry, error)
            try:
                persist()
            except OSError as log_error:
                error.add_note(f"Could not record verification failure: {log_error}")
            raise
        persist()
        return {field: entry[field] for field in ("revision", "method", "execution", "returned", "observed")}
