"""Create an installable JiuwenSwarm ZIP from a prebuilt Computer Use wheel."""

import argparse
import json
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent


def build_plugin(wheel: Path, output: Path) -> None:
    """Copy the plugin and the unpacked wheel into one installable archive."""
    with ZipFile(wheel) as runtime:
        names = set(runtime.namelist())
        required = {"computer_use/_resources/backend.json", "computer_use_mcp/session.py"}
        if not required.issubset(names):
            raise ValueError("Computer Use wheel must contain a prebuilt desktop backend")
        session = runtime.read("computer_use_mcp/session.py")
        if b"worker_env" not in session:
            raise ValueError("Build the Computer Use wheel from the same plugin revision")
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        metadata = next(name for name in names if name.endswith(".dist-info/WHEEL"))
        tags = [line[5:] for line in runtime.read(metadata).decode().splitlines() if line.startswith("Tag: ")]
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
            archive.writestr("wheel-tags.json", json.dumps(tags))
            for source in sorted(ROOT.glob("*.py")):
                if source.name != Path(__file__).name:
                    archive.write(source, f"jiuwenswarm_computer_use/{source.name}")
            for item in runtime.infolist():
                member = PurePosixPath(item.filename)
                if item.is_dir():
                    continue
                if member.is_absolute() or ".." in member.parts or "\\" in item.filename:
                    raise ValueError(f"Invalid wheel path: {item.filename}")
                archive.writestr(f"vendor/{member}", runtime.read(item))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    build_plugin(args.wheel, args.output)


if __name__ == "__main__":
    main()
