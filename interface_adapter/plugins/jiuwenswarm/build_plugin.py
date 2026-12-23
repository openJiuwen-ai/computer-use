# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Assemble one shared SDK and the supported native backends into a JiuwenSwarm plugin."""

import argparse
import hashlib
import io
import json
import stat
import subprocess
from collections import defaultdict
from collections.abc import Iterable
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from packaging.tags import Tag, parse_tag
from packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parents[2]
LINUX_PYTHONS = ("cp311", "cp312", "cp313", "cp314")
PLATFORMS = {
    "macosx_14_0_arm64": "macos-arm64",
    "macosx_14_0_x86_64": "macos-x86_64",
    "win_amd64": "windows-x86_64",
    "manylinux_2_28_x86_64": "linux-x86_64",
    "manylinux_2_28_aarch64": "linux-aarch64",
}
_RESOURCES = "computer_use/_resources/"
_ENGINE = "computer_use/interaction/read/accessibility/_ax_read."


def _wheel_members(archive: ZipFile) -> set[str]:
    entries = [entry for entry in archive.infolist() if not entry.is_dir()]
    members = {entry.filename for entry in entries}
    if len(entries) != len(members):
        raise ValueError(f"Duplicate members in {archive.filename}")
    for entry in entries:
        name = entry.filename
        path = PurePosixPath(name)
        invalid_path = path.is_absolute() or ".." in path.parts or any(c in name for c in "\\:")
        if invalid_path or stat.S_ISLNK(entry.external_attr >> 16):
            raise ValueError(f"Invalid wheel path: {name}")
    return members


def _wheel_tag(wheel: Path, archive: ZipFile, members: set[str]) -> tuple[Tag, str]:
    name, version, _, filename_tags = parse_wheel_filename(wheel.name)
    if name != "openjiuwen-computeruse" or len(filename_tags) != 1:
        raise ValueError(f"Unexpected wheel: {wheel.name}")
    (tag,) = filename_tags
    if (tag.interpreter, tag.abi) != ("cp311", "abi3") or tag.platform not in PLATFORMS:
        raise ValueError(f"Expected a supported cp311-abi3 wheel: {wheel.name}")
    (metadata_path,) = (name for name in members if name.count("/") == 1 and name.endswith(".dist-info/WHEEL"))
    metadata = BytesParser().parsebytes(archive.read(metadata_path.replace("/WHEEL", "/METADATA")))
    headers = BytesParser().parsebytes(archive.read(metadata_path))
    tags = {tag for value in headers.get_all("Tag", []) for tag in parse_tag(value)}
    identity = (canonicalize_name(metadata.get("Name", "")), metadata.get("Version"))
    if tags != filename_tags or identity != (name, str(version)):
        raise ValueError(f"Wheel metadata does not match its filename: {wheel.name}")
    return tag, str(version)


def _shared_file(name: str) -> bool:
    if name.startswith((_RESOURCES, _ENGINE)) or name.endswith(".pyc"):
        return False
    return name.startswith(("computer_use/", "computer_use_mcp/")) or ".dist-info/licenses/" in name


def _backend_files(archive: ZipFile, members: set[str], target: str) -> dict[str, bytes]:
    metadata = archive.read(_RESOURCES + "backend.json")
    backend = json.loads(metadata)
    if backend.get("target") != target or not backend.get("files"):
        raise ValueError(f"Wheel platform does not match its desktop backend: {archive.filename}")
    if target.startswith("linux-") and not any(
        PurePosixPath(name).parent.as_posix() == "os_adapter/linux/.build" and name.endswith(".whl")
        for name in backend["files"]
    ):
        raise ValueError(f"Use a Linux release wheel with the portable desktop driver: {archive.filename}")
    native = _ENGINE + ("pyd" if target.startswith("windows-") else "abi3.so")
    if native not in members:
        raise ValueError(f"Stable ABI read engine is missing from {archive.filename}")
    files = {native: archive.read(native), _RESOURCES + "backend.json": metadata}
    hashes = {"backend.json": hashlib.sha256(metadata).hexdigest()}
    for name, details in backend["files"].items():
        path = _RESOURCES + name
        payload = archive.read(path)
        if hashlib.sha256(payload).hexdigest() != details.get("sha256"):
            raise ValueError(f"Backend file checksum mismatch: {path}")
        files[path] = payload
        hashes[name] = details["sha256"]
    files[_RESOURCES + "manifest.json"] = json.dumps(hashes, sort_keys=True).encode()
    return files


def _write_layer(package: ZipFile, name: str, files: dict[str, bytes]) -> dict:
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as layer:
        for path, data in sorted(files.items()):
            layer.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED)
    data = buffer.getvalue()
    package.writestr(name, data, compress_type=ZIP_STORED)
    return {
        "archive": name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "files": {path: hashlib.sha256(payload).hexdigest() for path, payload in files.items()},
    }


def _stage_linux(destination: Path, target: str, python_tag: str) -> None:
    from computer_use_native_tools.native import stage_linux_runtime

    stage_linux_runtime(SOURCE, destination, target=target, python_tag=python_tag)


def _collect_linux_layers(staging: Path, targets: set[str]) -> dict[tuple[str, ...], dict[str, bytes]]:
    # Group files by the desktop ABIs that can share the exact same bytes.
    files = defaultdict(dict)
    for platform, target in PLATFORMS.items():
        if str(Tag("cp311", "abi3", platform)) not in targets:
            continue
        for abi in LINUX_PYTHONS:
            tag = str(Tag(abi, abi, platform))
            directory = staging / tag
            _stage_linux(directory, target, abi)
            if not (directory / "__main__.py").is_file():
                raise ValueError(f"Linux desktop runtime is incomplete: {tag}")
            for path in sorted(directory.rglob("*")):
                if path.is_file() and path.suffix != ".pyc":
                    name = path.relative_to(directory).as_posix()
                    data = path.read_bytes()
                    files[name].setdefault(data, []).append(tag)
    groups = defaultdict(dict)
    for name, replicas in files.items():
        for data, tags in replicas.items():
            groups[tuple(tags)][name] = data
    return groups


def _read_wheels(
    wheels: Iterable[Path], *, single_platform: bool
) -> tuple[dict[str, bytes], dict[str, dict[str, bytes]]]:
    # A worker must know how to bind this plugin's driver, even when all five
    # wheels consistently contain the same older SDK.
    required = {
        "computer_use_mcp/preview/targets.py": SOURCE / "interface_adapter/mcp/preview/targets.py",
        "computer_use_mcp/preview/stream.py": SOURCE / "interface_adapter/mcp/preview/stream.py",
        "computer_use_mcp/session.py": SOURCE / "interface_adapter/mcp/session.py",
        "computer_use_mcp/windows_worker.py": SOURCE / "interface_adapter/mcp/windows_worker.py",
        "computer_use/paths.py": SOURCE / "computer_use_engine/paths.py",
        "computer_use/native/macos_app.py": SOURCE / "computer_use_engine/native/macos_app.py",
        "computer_use/native/connection.py": SOURCE / "computer_use_engine/native/connection.py",
    }
    sdk = {}
    backends = {}
    versions = set()
    for wheel in sorted(wheels):
        with ZipFile(wheel) as archive:
            members = _wheel_members(archive)
            tag, version = _wheel_tag(wheel, archive, members)
            if str(tag) in backends:
                raise ValueError(f"Duplicate wheel tag: {tag}")
            portable = {name: archive.read(name) for name in members if _shared_file(name)}
            if any(
                portable.get(path, b"").replace(b"\r\n", b"\n") != source.read_bytes().replace(b"\r\n", b"\n")
                for path, source in required.items()
            ):
                raise ValueError(f"Rebuild {wheel.name} from the same plugin revision")
            if sdk and portable != sdk:
                raise ValueError(f"Shared SDK contents do not match: {wheel.name}")
            sdk = portable
            backends[str(tag)] = _backend_files(archive, members, PLATFORMS[tag.platform])
            versions.add(version)
    if single_platform and len(backends) != 1:
        raise ValueError("Supply exactly one wheel for a single-platform build")
    missing = {str(Tag("cp311", "abi3", platform)) for platform in PLATFORMS} - backends.keys()
    if missing and not single_platform:
        raise ValueError(f"Missing plugin wheel tags: {', '.join(sorted(missing))}")
    if len(versions) != 1:
        raise ValueError("Plugin wheels must have the same SDK version")
    return sdk, backends


def _write_backend(archive, tag, files):
    layer = _write_layer(archive, f"backends/{tag}.zip", files)
    metadata = json.loads(files[_RESOURCES + "backend.json"])
    layer["executables"] = [_RESOURCES + name for name, info in metadata["files"].items() if info["mode"] & 0o111]
    return layer


def build_plugin(wheels: Iterable[Path], output: Path, *, single_platform=False) -> None:
    """A release includes all backends. A local build may select a single wheel explicitly."""
    sdk, backends = _read_wheels(wheels, single_platform=single_platform)
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    sources = [source for source in sorted(ROOT.glob("*.py")) if source.name != Path(__file__).name]
    package = PurePosixPath(manifest["extensions"][0]["module"]).parent.name
    with TemporaryDirectory(dir=output.parent) as temp:
        pending = Path(temp) / output.name
        linux = defaultdict(list)
        with ZipFile(pending, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
            for source in sources:
                if source.name != "worker.py":
                    archive.write(source, f"{package}/{source.name}")
            sdk["worker.py"] = (ROOT / "worker.py").read_bytes()
            shared = _write_layer(archive, "sdk.zip", sdk)
            native = {tag: _write_backend(archive, tag, files) for tag, files in sorted(backends.items())}
            targets = {tag for tag in backends if "manylinux" in tag}
            groups = _collect_linux_layers(Path(temp), targets) if targets else {}
            for number, (tags, files) in enumerate(sorted(groups.items())):
                layer = _write_layer(archive, f"linux/{number}.zip", files)
                for tag in tags:
                    linux[tag].append(layer)
            index = {"sdk": shared, "backends": native, "linux": dict(linux)}
            archive.writestr("runtimes.json", json.dumps(index, sort_keys=True))
        pending.replace(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", required=True, nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--single-platform", action="store_true", help="Build for one supplied platform only.")
    args = parser.parse_args()
    try:
        build_plugin(args.wheel, args.output, single_platform=args.single_platform)
    except (KeyError, OSError, RuntimeError, ValueError, BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f"Could not package Computer Use plugin: {error}\n")


if __name__ == "__main__":
    main()
