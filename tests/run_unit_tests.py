# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run the hosted unit-test suite without resolving optional Agent dependencies."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def main():
    with TemporaryDirectory() as directory:
        python = Path(directory) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run(["uv", "venv", directory], cwd=ROOT, check=True)
        # Project sync locks all extras. Resolve just the editable SDK and the two selected groups.
        subprocess.run(
            ["uv", "pip", "install", "--python", python, "-e", ".", "--group", "test", "--group", "build"],
            cwd=ROOT,
            check=True,
        )
        command = [python, "-m", "pytest", "tests/unit_tests", *sys.argv[1:]]
        return subprocess.run(command, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
