# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One editable Python file per application and atomic publication of checked bytes."""

import json
import os
import re
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from .source import Definition, checked_source, digest
from .store import read_json


def write_json(path, data):
    tmp = path.with_name(f".{path.name}-{uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def locked(directory):
    """Serialize writers for this app. Published readers only consult the atomic pointer."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / ".publish.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def editable_source(library, key, *, initialize=False, onto=None):
    """Run under the app's lock. Only initialize a missing file, including for older published libraries."""
    directory = library.app_directory(key)
    state = directory / ".compile"
    state.mkdir(mode=0o700, exist_ok=True)
    source = directory / "experience.py"
    card = library.active(key) or {}
    active = card.get("revision")
    if not source.exists():
        if not initialize:
            raise FileNotFoundError(f"Create or locate the working source first with path {key}")
        if active:
            initial = checked_source(library.snapshot(key, active) / source.name, active)
        else:
            label = re.findall(r"[A-Za-z0-9]+", key.rsplit(".", 1)[-1])
            name = "".join(part[:1].upper() + part[1:] for part in label)
            if not name.isidentifier() or name == "App":
                name = "Application"
            initial = f"from computer_use import App\n\n\nclass {name}(App):\n    pass\n"
        # An editor may create the file independently while discovering this directory.
        try:
            with source.open("xb") as stream:
                stream.write(initial.encode("utf-8"))
        except FileExistsError:
            pass
    marker = state / "base.json"
    base = read_json(marker) if marker.exists() else active
    if onto is not None and onto != active:
        raise ValueError(f"The requested base differs from the active revision {active}")
    if base != active and onto is None and digest(source.read_bytes().decode("utf-8")) != active:
        current = library.snapshot(key, active) / source.name
        raise ValueError(f"Active revision changed. Merge {current} into {source}, then run path {key} --onto {active}")
    if not marker.exists() or base != active:
        write_json(marker, active)
    return source, card


def journal_path(source, revision, base):
    return source.parent / ".compile" / f"{base or 'new'}-{revision}.json"


def publish(library, key, revision, *, aliases=(), remove=()):
    """Select the exact verified bytes without importing the class or executing the check."""
    directory = library.app_directory(key)
    with locked(directory):
        path, active = editable_source(library, key)
        source = checked_source(path, revision)
        definition = Definition(source)
        base = active.get("revision")
        previous, inherited = None, {}
        if base:
            snapshot = library.snapshot(key, base)
            previous = Definition(checked_source(snapshot / path.name, base))
            inherited = read_json(snapshot / "checks.json")
        removed = previous.public - definition.public if previous else set()
        if removed != set(remove):
            raise ValueError(f"Confirm the removed public methods with --remove for each of {sorted(removed)}")
        if previous is None and not definition.public:
            raise ValueError("Define and verify a public method before publishing")
        log = journal_path(path, revision, base)
        checked = read_json(log) if log.exists() else {}
        for method, rows in checked.items():
            latest = {json.dumps(row["args"], sort_keys=True): row["status"] for row in rows}
            if any(status != "verified" for status in latest.values()):
                raise ValueError(f"{method} has a failed or unfinished verification for this revision")
        missing = definition.affected(previous) - checked.keys()
        if missing:
            raise ValueError("Verify the current source for: " + ", ".join(sorted(missing)))
        checks = {name: checked.get(name, inherited.get(name, [])) for name in sorted(definition.public)}
        card = {
            "app": key,
            "class_name": definition.cls.name,
            "revision": revision,
            "methods": definition.catalog(),
            "aliases": list(dict.fromkeys((*active.get("aliases", ()), definition.cls.name, *aliases))),
        }
        snapshot = library.snapshot(key, revision)
        if not snapshot.exists():
            snapshot.parent.mkdir(exist_ok=True)
            with TemporaryDirectory(dir=snapshot.parent) as staging:
                destination = Path(staging) / "snapshot"
                destination.mkdir()
                (destination / path.name).write_bytes(source.encode("utf-8"))
                write_json(destination / "checks.json", checks)
                write_json(destination / "catalog.json", card)
                destination.rename(snapshot)
        checked_source(snapshot / path.name, revision)
        write_json(directory / "active.json", card)
        write_json(directory / ".compile" / "base.json", revision)
        return card


def rollback(library, key, revision):
    directory = library.app_directory(key)
    with locked(directory):
        snapshot = library.snapshot(key, revision)
        checked_source(snapshot / "experience.py", revision)
        card = read_json(snapshot / "catalog.json")
        write_json(directory / "active.json", card)
        return card
