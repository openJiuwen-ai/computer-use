# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Install immutable plugin generations. Rebuild a damaged copy only from the shipped layers."""

import hashlib
import json
import os
import re
import shutil
import stat
from functools import lru_cache
from pathlib import PurePosixPath
from uuid import uuid4
from zipfile import ZipFile

from filelock import FileLock

_WINDOWS = os.name == "nt"


def content_id(files, executables):
    data = json.dumps([files, sorted(executables)], sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def _safe_file(name):
    path = PurePosixPath(name)
    return (
        bool(path.parts)
        and path.as_posix() == name
        and not path.is_absolute()
        and ".." not in path.parts
        and not any(char in name for char in "\\:\0")
    )


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _entries(directory, prefix=""):
    with os.scandir(directory) as children:
        for item in children:
            name = prefix + item.name
            info = item.stat(follow_symlinks=False)
            if _linked(info):
                raise ValueError("Unexpected link in plugin runtime")
            if stat.S_ISDIR(info.st_mode):
                yield from _entries(item.path, name + "/")
            elif stat.S_ISREG(info.st_mode):
                if item.name != ".DS_Store":
                    yield name, (info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            else:
                raise ValueError("Runtime file must be a regular file")


@lru_cache(maxsize=4096)
def _digest(path, stamp):
    # Never trust a checksum stored in the writable cache itself.
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _valid(directory, files, executables):
    try:
        if not directory.is_dir() or _linked(directory.lstat()):
            return False
        count = 0
        for name, stamp in _entries(directory):
            if os.name != "nt" and bool(stamp[1] & 0o111) != (name in executables):
                return False
            if name not in files or _digest(directory / name, stamp) != files[name]:
                return False
            count += 1
        return count == len(files)
    except (OSError, ValueError):
        return False


def _extract(root, layer, target):
    archive = layer["archive"]
    if not re.fullmatch(r"(?:sdk|backends/[\w.-]+|linux/\d+)\.zip", archive):
        raise ValueError("Invalid plugin runtime archive path")
    with (root / archive).open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != layer["sha256"]:
            raise ValueError(f"Plugin runtime checksum mismatch: {archive}")
        source.seek(0)
        with ZipFile(source) as compressed:
            for name in layer["files"]:
                path = target / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with compressed.open(name) as member, path.open("xb") as output:
                    shutil.copyfileobj(member, output)
                if name in layer.get("executables", ()):
                    path.chmod(0o755)


def install(root, layers, directory, *, folder):
    """Verify and publish an SDK or Linux runtime."""
    files = {}
    executables = set()
    for layer in layers:
        for name, digest in layer["files"].items():
            if name in files or not _safe_file(name) or not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("Invalid plugin runtime entry")
            files[name] = digest
        executables.update(layer.get("executables", ()))
    if not files or not executables.issubset(files):
        raise ValueError("Invalid plugin runtime manifest")
    key = content_id(files, executables)
    # A frozen WorkSwarm worker recognizes a runtime by its adjacent manifest.
    manifest = (root / "manifest.json").read_bytes()
    key = hashlib.sha256(key.encode() + manifest).hexdigest()[:20]
    destination = directory / key
    runtime = destination / folder

    def ready():
        try:
            if not destination.is_dir() or _linked(destination.lstat()):
                return False
            descriptor = destination / "manifest.json"
            if _linked(descriptor.lstat()) or descriptor.read_bytes() != manifest:
                return False
        except OSError:
            return False
        return _valid(runtime, files, executables)

    if ready():
        return runtime
    # Windows applies a special owner-only ACL for 0700. The owner of an
    # elevated install can be Administrators rather than the signed-in user.
    mode = 0o777 if _WINDOWS else 0o700
    directory.mkdir(mode=mode, parents=True, exist_ok=True)
    with FileLock(str(directory / f".{key}.lock"), timeout=30):
        if ready():
            return runtime
        # Only the lock owner can be preparing this key. Clear interrupted staging.
        staging = directory / f".{key}.pending"
        if staging.is_symlink() or staging.is_file():
            staging.unlink()
        elif staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(mode=mode)
        try:
            for layer in layers:
                _extract(root, layer, staging / folder)
            (staging / "manifest.json").write_bytes(manifest)
            if not _valid(staging / folder, files, executables):
                raise ValueError("Plugin runtime integrity check failed")
            previous = directory / f".{uuid4().hex}"
            if destination.exists() or destination.is_symlink():
                destination.rename(previous)
            try:
                staging.rename(destination)
            except OSError:
                if previous.exists() and not destination.exists():
                    previous.rename(destination)
                raise
            if previous.is_symlink() or previous.is_file():
                previous.unlink(missing_ok=True)
            elif previous.is_dir():
                shutil.rmtree(previous, ignore_errors=True)
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
    return runtime
