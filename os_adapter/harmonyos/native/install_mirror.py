# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Install just the video extension from a local HOScrcpy SDK archive."""

import hashlib
import logging
import sys
from pathlib import Path
from zipfile import ZipFile

JAR_SHA256 = "aec675b7bc0cf2594cea3b02756d07d6199622a18dc4cfdbdab8f9446863064e"
LIBRARY = "libscrcpy_server_unix_6.8-20260801.z.so"


def install(archive):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != JAR_SHA256:
        raise SystemExit("Expected the official hosScrcpy-1.0.20-beta.jar release from HOScrcpy v1.0.17-beta.")
    target = Path.home() / ".local/share/computer-use/harmonyos" / LIBRARY
    with ZipFile(archive) as jar:
        content = jar.read("libscrcpy/" + LIBRARY)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.exists() and target.read_bytes() != content:
        raise SystemExit(f"Unexpected library at {target}. Choose a different location via CUA_HARMONYOS_MIRROR.")
    if not target.exists():
        with target.open("xb") as output:
            output.write(content)
    return target


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(message)s")
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python install_mirror.py hosScrcpy-1.0.20-beta.jar")
    logging.getLogger(__name__).info("%s", install(Path(sys.argv[1])))
