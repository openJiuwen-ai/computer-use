# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Launch an isolated WebKit window. All observations and actions go through the Agent."""

import hashlib
import json
import os
import platform
import plistlib
import selectors
import subprocess
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
APP_NAME = "Use Case"
HOME = Path.home() / "Library" / "Caches" / "com.openjiuwen.cua.live"
DATA_URL = "https://raw.githubusercontent.com/vega/vega-datasets/main/data/cars.json"
DIGEST = "f686a53678b21f4231e2f6a5ba7ce5761d9d39204fccdea1caa29fb8c460e319"


def child_environment():
    return {key: os.environ[key] for key in ("HOME", "USER", "TMPDIR", "LANG", "PATH") if key in os.environ}


def _executable():
    source = (HERE / "Browser.swift").read_bytes()
    version = platform.machine() + "-" + hashlib.sha256(source).hexdigest()
    cache = HOME / version
    bundle = cache / f"{APP_NAME}.app"
    relative = Path("Contents/MacOS") / APP_NAME
    binary = bundle / relative
    if os.access(binary, os.X_OK):
        return binary
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as temp:
        app = Path(temp) / bundle.name
        src = Path(temp) / "Browser.swift"
        src.write_bytes(source)
        (app / relative).parent.mkdir(parents=True)
        info = {
            "CFBundleName": APP_NAME,
            "CFBundleIdentifier": "org.openjiuwen.usecase.browser",
            "CFBundleExecutable": APP_NAME,
            "CFBundlePackageType": "APPL",
        }
        (app / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
        env = child_environment()
        subprocess.run(["/usr/bin/xcrun", "swiftc", src, "-o", app / relative], env=env, check=True)
        subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", app], env=env, check=True)
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", app], env=env, check=True)
        try:
            app.rename(bundle)
        except OSError:
            if not os.access(binary, os.X_OK):
                raise
    return binary


def prepare(case):
    if case in ("studio", "form"):
        return HERE / f"{case}.html"
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = HOME / "cars.json"
    raw = data.read_bytes() if data.exists() else b""
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        with urllib.request.urlopen(DATA_URL, timeout=20) as reply:
            raw = reply.read(512000)
        if hashlib.sha256(raw).hexdigest() != DIGEST:
            raise RuntimeError("车表数据摘要校验失败")
        data.write_bytes(raw)
    html = (HERE / "cars.html").read_text(encoding="utf-8")
    if case == "revision":
        # The stock data only distinguishes Europe. Use named synthetic rows
        # for this trial alone, without inferring a country from a brand.
        rows = json.loads(raw)
        for cylinders, power in ((4, 75), (6, 160), (4, 105)):
            rows.append(
                {
                    **rows[0],
                    "Origin": "Germany",
                    "Name": f"fixture {power}",
                    "Cylinders": cylinders,
                    "Horsepower": power,
                }
            )
        raw = json.dumps(rows).encode()
        html = html.replace("'欧洲','日本'", "'欧洲','日本','德国'")
        html = html.replace("'Europe','Japan'", "'Europe','Japan','Germany'")
    html = html.replace("/*DATA*/[]", raw.decode())
    path = HOME / ("revision.html" if case == "revision" else "cars.html")
    path.write_text(html, encoding="utf-8")
    return path


@contextmanager
def browser(case):
    source = prepare(case)
    with subprocess.Popen(
        [_executable(), source], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=child_environment()
    ) as proc:
        try:
            with selectors.DefaultSelector() as events:
                events.register(proc.stdout, selectors.EVENT_READ)
                if not events.select(10) or proc.stdout.readline(16) != b"ready\n":
                    raise RuntimeError("演示窗口未就绪")
            yield None
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.terminate()
