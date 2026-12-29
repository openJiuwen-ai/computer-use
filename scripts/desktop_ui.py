# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Compile the UI from a desktop wheel and verify the matching Electron download."""

import hashlib
import json
import shutil
import subprocess


def copy_ui(source, ui):
    shutil.copytree(source / "dist", ui / "dist")
    for name in ("index.html", "dropdown.html", "package.json", "panel.css"):
        shutil.copy2(source / name, ui / name)


def build_ui(home, cli, archive, work, platform):
    source = work / "desktop"
    shutil.copytree(cli / "desktop", source)
    npm = shutil.which("npm")
    node = shutil.which("node")
    if not npm or not node:
        raise FileNotFoundError("Building the desktop installer requires Node.js and npm.")
    subprocess.run(
        [npm, "ci", "--ignore-scripts", "--include=dev", "--no-audit", "--no-fund", "--prefer-offline"],
        cwd=source,
        check=True,
    )
    subprocess.run([node, "node_modules/typescript/bin/tsc"], cwd=source, check=True)
    copy_ui(source, home / "ui")

    electron = source / "node_modules/electron"
    version = json.loads((electron / "package.json").read_bytes())["version"]
    name = f"electron-v{version}-{platform}.zip"
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != json.loads((electron / "checksums.json").read_bytes())[name]:
        raise ValueError(f"Expected the official {name} archive.")
