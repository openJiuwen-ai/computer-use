# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Real local WebKit session, a read-only pixel stream, and a separate SDK driver."""

import hashlib
import os
import platform
import plistlib
import subprocess
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from computer_use import Computer
from computer_use.session.results import display_read_results

from computer_use_agent.live.frames import Frames
from computer_use_agent.live.window import Window

HERE = Path(__file__).resolve().parent
HOME = Path.home() / "Library" / "Caches" / "com.openjiuwen.cua.live"
DATA_URL = "https://raw.githubusercontent.com/vega/vega-datasets/main/data/cars.json"
DIGEST = "f686a53678b21f4231e2f6a5ba7ce5761d9d39204fccdea1caa29fb8c460e319"


def child_environment():
    return {key: os.environ[key] for key in ("HOME", "USER", "TMPDIR", "LANG", "PATH") if key in os.environ}


def _executable():
    source = (HERE / "Browser.swift").read_bytes()
    version = platform.machine() + "-" + hashlib.sha256(source).hexdigest()
    cache = HOME / version
    bundle = cache / "JiuwenLab.app"
    relative = Path("Contents/MacOS/JiuwenLab")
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
            "CFBundleName": "JiuwenLab",
            "CFBundleIdentifier": "org.openjiuwen.lab.browser",
            "CFBundleExecutable": "JiuwenLab",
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
    if case == "studio":
        return HERE / "studio.html"
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = HOME / "cars.json"
    raw = data.read_bytes() if data.exists() else b""
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        with urllib.request.urlopen(DATA_URL, timeout=20) as reply:
            raw = reply.read(512000)
        if hashlib.sha256(raw).hexdigest() != DIGEST:
            raise RuntimeError("车表数据摘要校验失败")
        data.write_bytes(raw)
    html = (HERE / "cars.html").read_text(encoding="utf-8").replace("/*DATA*/[]", raw.decode())
    path = HOME / "cars.html"
    path.write_text(html, encoding="utf-8")
    return path


def _receive(pipe):
    header = pipe.readline()
    if not header:
        raise EOFError("WebKit closed")
    ts, size = map(int, header.split())
    if not 1 <= size <= 8_000_000:
        raise ValueError("Invalid frame size")
    data = pipe.read(size)
    if len(data) != size:
        raise EOFError("Truncated frame")
    return ts / 1e9, data


@contextmanager
def browser(case):
    source = prepare(case)
    with subprocess.Popen(
        [_executable(), source], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=child_environment()
    ) as proc:
        frames = Frames(lambda: _receive(proc.stdout))
        try:
            proc.stdin.write(b"frames\n")
            proc.stdin.flush()
            frames.thread.start()
            frames.current(timeout=8)
            with display_read_results(lambda _: None), Computer(allow_global_input=False) as computer:
                deadline = time.monotonic() + 8
                while True:
                    options = [
                        w for w in computer.list_windows(app_name="JiuwenLab").windows if w.title == "Jiuwen Lab"
                    ]
                    if len(options) == 1:
                        break
                    if time.monotonic() >= deadline:
                        raise RuntimeError("无法唯一定位独立 WebKit 窗口")
                    time.sleep(0.15)
                win = Window(computer.app(options[0].app_id), frames)
                win.ref = options[0].window_ref
                win.refresh()
                yield win
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.terminate()
            frames.thread.join(timeout=2)
