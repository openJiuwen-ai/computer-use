# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Manage only sealed, app-owned artifacts. No recursive directory deletion or shared SDK log scans."""

import json
import os
import re
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from uuid import uuid4

from computer_use_agent.async_agent.common import pack

_LIMIT = 2 * 1024**3
_DAYS = {"image": 3, "sdk": 3, "detail": 7, "summary": 30}
_LOCK = threading.RLock()
_SDK_NAME = re.compile(r"\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d-\d{3}Z-[a-f0-9-]{36}\.jsonl")
_OWNER = "openjiuwen-cua-desktop-v1"


def activity_root():
    return Path.home() / ".computer-use" / "logs" / "desktop"


def sdk_log_root():
    return activity_root() / "sdk"


def private_file(path):
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb")


def ensure_conversation(folder):
    for directory in (folder.parent, folder):
        if directory.is_symlink():
            raise OSError("Unexpected desktop log symlink")
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)


def _regular(path):
    return not path.is_symlink() and path.is_file()


def _directory(path):
    return not path.is_symlink() and path.is_dir()


def seal(folder, name, files):
    """Publish ownership last. Later edits or replacements make individual files unmanaged."""
    entries = {}
    for path in files:
        stat = path.stat()
        entries[path.relative_to(folder).as_posix()] = [stat.st_size, stat.st_mtime_ns]
    with private_file(folder / f".desktop-{name}") as stream:
        stream.write(pack({"owner": _OWNER, "conversation": folder.name, "entries": entries}).encode())


def complete_sdk_logs(conversation):
    """Called only after the desktop's private MCP worker has closed its own journal."""
    root = sdk_log_root()
    folder = root / conversation
    if not re.fullmatch("[0-9a-f]{32}", conversation) or not _directory(root) or not _directory(folder):
        return
    files = []
    for path in folder.iterdir():
        if _SDK_NAME.fullmatch(path.name) and _regular(path):
            with path.open("rb") as stream:
                try:
                    header = json.loads(stream.readline(4096))
                except ValueError:
                    continue
            if isinstance(header, dict) and header.get("kind") == "session" and header.get("sdkVersion"):
                files.append(path)
    if files:
        seal(folder, "sdk", files)
        clean_logs()


def _kind(name, index):
    if index == "sdk":
        return "sdk" if _SDK_NAME.fullmatch(name) else None
    if name == f"{index}.json":
        return "summary"
    if re.fullmatch(r"[0-9]+/trace\.jsonl\.gz", name):
        return "detail"
    if re.fullmatch(r"[0-9]+/[a-f0-9]{64}\.jpg", name):
        return "image"
    return None


def _records(root, conversation=None):
    for base in (root, root / "sdk"):
        if not _directory(base) or root.is_symlink():
            continue
        for folder in [base / conversation] if conversation else base.iterdir():
            if not re.fullmatch("[0-9a-f]{32}", folder.name) or not _directory(folder):
                continue
            for marker in folder.glob(".desktop-*"):
                index = marker.name.removeprefix(".desktop-")
                if not (index.isdecimal() if base == root else index == "sdk") or not _regular(marker):
                    continue
                try:
                    manifest = json.loads(marker.read_bytes())
                except (ValueError, FileNotFoundError):
                    continue
                if not isinstance(manifest, dict) or manifest.get("owner") != _OWNER:
                    continue
                if manifest.get("conversation") != folder.name or not isinstance(manifest.get("entries"), dict):
                    continue
                for name, signature in manifest["entries"].items():
                    kind = _kind(name, index)
                    path = folder / name
                    if not kind or path.parent.is_symlink() or not _regular(path):
                        continue
                    stat = path.stat()
                    if signature == [stat.st_size, stat.st_mtime_ns]:
                        yield kind, path, stat.st_size, marker


def _manage(root, clean):
    now = time.time()
    result = {f"{kind}_bytes": 0 for kind in _DAYS}
    result.update(limit_bytes=_LIMIT, expired_bytes=0, removed_bytes=0, bytes=0, protected_bytes=0)
    candidates = []
    live = set()
    touched = set()
    with _LOCK:
        for kind, path, size, marker in _records(root):
            result[f"{kind}_bytes"] += size
            result["bytes"] += size
            if any((parent / ".keep").exists() for parent in (path.parent, marker.parent, root / marker.parent.name)):
                result["protected_bytes"] += size
                live.add(marker)
                continue
            modified = marker.stat().st_mtime
            expired = now - modified >= _DAYS[kind] * 86400
            candidates.append((not expired, _DAYS[kind], modified, path, kind, size, marker))
        for fresh, _, _, path, kind, size, marker in sorted(candidates):
            if fresh and result["bytes"] - result["expired_bytes"] <= _LIMIT:
                live.add(marker)
                continue
            if clean:
                path.unlink()
                touched.add(marker)
                if path.parent != marker.parent:
                    _remove_empty(path.parent)
                result["removed_bytes"] += size
                result["bytes"] -= size
                result[f"{kind}_bytes"] -= size
            else:
                result["expired_bytes"] += size
        for marker in touched - live:
            marker.unlink(missing_ok=True)
            _remove_empty(marker.parent)
    return result


def _remove_empty(folder):
    try:
        folder.rmdir()
    except OSError:
        pass  # Keep unrelated, partial, or retained files in place.


def log_stats():
    return _manage(activity_root(), False)


def clean_logs(root=None):
    return _manage(root or activity_root(), True)


def export_activity(folder, *, detailed=False):
    """A unique ZIP per export. Only an explicit full export includes free-form output or desktop evidence."""
    with _LOCK:
        files = [
            (kind, path) for kind, path, _, _ in _records(folder.parent, folder.name) if detailed or kind == "summary"
        ]
        if not files:
            return None
        target = folder.parent / f"desktop-{folder.name}-{uuid4().hex[:8]}.zip"
        with tempfile.NamedTemporaryFile(dir=folder.parent, delete=False) as tmp:
            pending = Path(tmp.name)
        try:
            with zipfile.ZipFile(pending, "w") as bundle:
                for kind, path in files:
                    if kind == "sdk":
                        bundle.write(path, "sdk/" + path.name, compress_type=zipfile.ZIP_DEFLATED)
                    elif detailed:
                        bundle.write(path, path.relative_to(folder))
                    else:
                        summary = json.loads(path.read_bytes())
                        for call in summary.get("calls", ()):
                            call.pop("raw_output", None)
                        bundle.writestr(path.name, pack(summary))
            pending.replace(target)
        finally:
            pending.unlink(missing_ok=True)
        return target
