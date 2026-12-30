# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Build a per-user Windows x64 installer from a Windows SDK wheel, CPython and Electron."""

import argparse
import hashlib
import logging
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from desktop_ui import build_ui
from desktop_voice import bundle_sensevoice
from PIL import Image

HERE = Path(__file__).resolve().parent
# https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip
EMBED_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"


def runtime(home, archive, wheel):
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != EMBED_SHA256:
            raise ValueError("Expected the official python-3.12.10-embed-amd64.zip archive.")
    target = home / "python"
    with zipfile.ZipFile(archive) as files:
        files.extractall(target)
    # No inherited site packages, PYTHONPATH, pip or registry configuration.
    (target / "python312._pth").write_text("python312.zip\n.\npackages\n", encoding="ascii")
    site = target / "packages"
    binary = target / "python.exe"
    uv = shutil.which("uv")
    if not uv:
        raise FileNotFoundError("Building the Windows installer requires uv.")
    subprocess.run(
        [
            uv,
            "pip",
            "install",
            "--python",
            binary,
            "--target",
            site,
            "--only-binary",
            ":all:",
            "--link-mode",
            "copy",
            "--no-installer-metadata",
            f"{wheel}[desktop]",
        ],
        check=True,
    )
    for directory in ("Scripts", "bin"):
        if (site / directory).is_dir():
            shutil.rmtree(site / directory)
    subprocess.run(
        [
            binary,
            "-IB",
            "-c",
            (
                "import computer_use_agent.cli.live, computer_use_agent.cli.async_session, numpy, "
                "sherpa_onnx, sounddevice, webrtcvad; "
                "from computer_use.paths import installed_backend_unavailable_reason as unavailable; "
                "assert unavailable() is None, unavailable()"
            ),
        ],
        check=True,
    )
    return site / "computer_use_agent/cli"


def launcher(work, cli):
    icon = work / "desktop.ico"
    with Image.open(cli / "panel/JiuwenCUA.png") as image:
        image.save(icon, sizes=[(size, size) for size in (16, 32, 48, 64, 128, 256)])
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            f"/win32icon:{icon}",
            "/out:app/openJiuwen CUA.exe",
            HERE / "desktop_launcher.cs",
        ],
        cwd=work,
        check=True,
    )


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("python", "wheel", "electron", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--iscc", default="ISCC.exe", help="Path to the Inno Setup 6 compiler")
    parser.add_argument(
        "--sensevoice-dir",
        type=Path,
        help="Local SenseVoice Small folder. Otherwise use the build cache (CUA_SENSEVOICE_CACHE_DIR) or download.",
    )
    args = parser.parse_args()
    version = args.wheel.name.split("-")[1].split("+")[0]
    args.output.mkdir(parents=True, exist_ok=True)
    setup = args.output.resolve() / f"openJiuwen-CUA-{version}-Windows-x64.exe"
    if setup.exists():
        parser.error(f"Will not overwrite {setup}")
    with tempfile.TemporaryDirectory(dir=setup.parent) as temp:
        work = Path(temp)
        home = work / "app/resources"
        cli = runtime(home, args.python, args.wheel.resolve())
        bundle_sensevoice(cli, args.sensevoice_dir, home / "python/python.exe")
        build_ui(home, cli, args.electron, work, "win32-x64")
        with zipfile.ZipFile(args.electron) as files:
            files.extractall(home / "electron")
        launcher(work, cli)
        subprocess.run(
            [
                args.iscc,
                "/Qp",
                f"/DReleaseVersion={version}",
                f"/DStage={work}",
                f"/O{work}",
                f"/F{setup.stem}",
                HERE / "desktop_windows.iss",
            ],
            check=True,
        )
        (work / setup.name).rename(setup)


if __name__ == "__main__":
    main()
