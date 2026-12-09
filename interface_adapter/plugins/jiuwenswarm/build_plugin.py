"""Combine the supported prebuilt Computer Use wheels into one JiuwenSwarm plugin."""

import argparse
import hashlib
import json
import stat
from collections.abc import Iterable
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from packaging.tags import parse_tag
from packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parents[2]
PYTHON_TAGS = ("cp311", "cp312", "cp313", "cp314")
PLATFORMS = {
    "macosx_14_0_arm64": "macos-arm64",
    "macosx_14_0_x86_64": "macos-x86_64",
    "win_amd64": "windows-x86_64",
    "manylinux_2_28_x86_64": "linux-x86_64",
    "manylinux_2_28_aarch64": "linux-aarch64",
}
_RESOURCES = "computer_use/_resources/"
_ENGINE = "computer_use/interaction/read/accessibility/_ax_read."


def _wheel_info(wheel: Path, session: bytes) -> tuple[set[str], str]:
    name, version, _, filename_tags = parse_wheel_filename(wheel.name)
    if name != "openjiuwen-computeruse":
        raise ValueError(f"Unexpected distribution: {wheel.name}")
    with ZipFile(wheel) as runtime:
        entries = [entry for entry in runtime.infolist() if not entry.is_dir()]
        members = {entry.filename for entry in entries}
        if len(entries) != len(members):
            raise ValueError(f"Duplicate members in {wheel.name}")
        for entry in entries:
            path = PurePosixPath(entry.filename)
            invalid_path = path.is_absolute() or ".." in path.parts or any(c in entry.filename for c in "\\:")
            if invalid_path or stat.S_ISLNK(entry.external_attr >> 16):
                raise ValueError(f"Invalid wheel path: {entry.filename}")
        (wheel_metadata,) = (
            path for path in members if path.count("/") == 1 and path.endswith(".dist-info/WHEEL")
        )
        metadata = BytesParser().parsebytes(runtime.read(wheel_metadata.replace("/WHEEL", "/METADATA")))
        wheel_headers = BytesParser().parsebytes(runtime.read(wheel_metadata))
        tags = {tag for value in wheel_headers.get_all("Tag", []) for tag in parse_tag(value)}
        identity = (canonicalize_name(metadata.get("Name", "")), metadata.get("Version"))
        if tags != filename_tags or identity != (name, str(version)):
            raise ValueError(f"Wheel metadata does not match its filename: {wheel.name}")
        if runtime.read("computer_use_mcp/session.py").replace(b"\r\n", b"\n") != session:
            raise ValueError(f"Rebuild {wheel.name} from the same plugin revision")
        backend = json.loads(runtime.read(_RESOURCES + "backend.json"))
        if any(PLATFORMS.get(tag.platform) != backend.get("target") for tag in tags):
            raise ValueError(f"Wheel platform does not match its desktop backend: {wheel.name}")
        files = backend["files"]
        if not files or not {f"{_RESOURCES}{path}" for path in files} <= members or not any(
            path.startswith(_ENGINE) and path.endswith((".so", ".pyd")) for path in members
        ):
            raise ValueError(f"Wheel requires a prebuilt desktop backend and read engine: {wheel.name}")
        if backend["target"].startswith("linux-") and not {
            "os_adapter/linux/.build/runtime/__main__.py",
            "os_adapter/linux/.build/runtime/computer_use_linux/__main__.py",
        } <= files.keys():
            raise ValueError(f"Linux wheel requires a staged desktop Python runtime: {wheel.name}")
    return {str(tag) for tag in tags}, str(version)


def build_plugin(wheels: Iterable[Path], output: Path) -> None:
    """Write one ZIP after validating the complete JiuwenSwarm release matrix."""
    session = (SOURCE / "interface_adapter/mcp/session.py").read_bytes().replace(b"\r\n", b"\n")
    runtimes = {}
    versions = set()
    for wheel in sorted(wheels):
        tags, version = _wheel_info(wheel, session)
        versions.add(version)
        overlap = tags & runtimes.keys()
        if overlap:
            raise ValueError(f"Duplicate wheel tags: {', '.join(sorted(overlap))}")
        runtimes.update(dict.fromkeys(tags, wheel))
    expected = {f"{abi}-{abi}-{platform}" for abi in PYTHON_TAGS for platform in PLATFORMS}
    missing = expected - runtimes.keys()
    if missing:
        raise ValueError(f"Missing plugin wheel tags: {', '.join(sorted(missing))}")
    if len(versions) != 1:
        raise ValueError("Plugin wheels must have the same SDK version")

    with TemporaryDirectory(dir=output.parent) as temp:
        pending = Path(temp) / output.name
        with ZipFile(pending, "w", compression=ZIP_DEFLATED) as archive:
            archive.write(ROOT / "manifest.json", "manifest.json")
            for source in sorted(ROOT.glob("*.py")):
                if source.name != Path(__file__).name:
                    archive.write(source, f"jiuwenswarm_computer_use/{source.name}")
            payloads = {}
            for wheel in sorted(set(runtimes.values())):
                with wheel.open("rb") as source:
                    digest = hashlib.file_digest(source, "sha256").hexdigest()
                payloads[wheel] = {"wheel": wheel.name, "sha256": digest}
                archive.write(wheel, f"wheels/{wheel.name}", compress_type=ZIP_STORED)
            index = {tag: payloads[wheel] for tag, wheel in sorted(runtimes.items())}
            archive.writestr("runtimes.json", json.dumps(index, sort_keys=True))
        pending.replace(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", required=True, nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        build_plugin(args.wheel, args.output)
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"Could not package Computer Use plugin: {error}\n")


if __name__ == "__main__":
    main()
