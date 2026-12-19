# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Build the small Android test APK locally with SDK tools, without Gradle or remote dependencies."""

import hashlib
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile

from computer_use.diagnostics import local_failure


def _tool(directory, name):
    for ext in (".exe", ".bat", "") if os.name == "nt" else ("",):
        candidate = directory / (name + ext)
        if candidate.is_file():
            return str(candidate)
    raise local_failure(f"Missing Android build tool {name} in {directory}", "execution_failed")


def _latest(directory, prefix=""):
    def version(path):
        return tuple(int(v) for v in path.name.removeprefix(prefix).split(".") if v.isdecimal())

    values = [p for p in directory.glob(f"{prefix}[0-9]*") if p.is_dir()]
    if not values:
        raise local_failure(
            f"Install Android SDK platforms and build-tools under {directory.parent}", "execution_failed"
        )
    return max(values, key=version)


def build_apk(cache, source=None):
    """Use a single per-user test signing key, including when two phones connect at once."""
    source = source or Path(__file__).with_name("native")
    digest = hashlib.sha256()
    for file in sorted(source.glob("*")):
        if file.suffix in (".java", ".xml"):
            digest.update(file.name.encode() + b"\0" + file.read_bytes())
    cache.mkdir(parents=True, exist_ok=True)
    apk = cache / f"agent-{digest.hexdigest()}.apk"
    if apk.is_file():
        return apk
    sdk_path = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if not sdk_path and shutil.which("adb"):
        sdk_path = Path(shutil.which("adb")).resolve().parents[1]
    if not sdk_path:
        raise local_failure("Set ANDROID_HOME or provide a prebuilt instrumentation APK", "execution_failed")
    sdk = Path(sdk_path)
    jar = _latest(sdk / "platforms", "android-") / "android.jar"
    tools = _latest(sdk / "build-tools")
    jdk = os.environ.get("JAVA_HOME")

    def java(name):
        return _tool(Path(jdk) / "bin", name) if jdk else name

    with TemporaryDirectory(dir=cache) as temp:
        work = Path(temp)

        def run(*args):
            try:
                subprocess.run(list(map(str, args)), cwd=work, capture_output=True, text=True, check=True, timeout=90)
            except subprocess.CalledProcessError as error:
                detail = (error.stderr or error.stdout or "")[-1500:]
                raise local_failure(f"{Path(args[0]).name} failed: {detail}", "execution_failed") from error
            except (OSError, subprocess.TimeoutExpired) as error:
                raise local_failure(f"Cannot run {Path(args[0]).name}: {error}", "execution_failed") from error

        key = cache / "instrumentation.p12"
        if not key.is_file():
            run(
                java("keytool"),
                "-genkeypair",
                "-keystore",
                "test.p12",
                "-storepass",
                "android",
                "-alias",
                "instrumentation",
                "-dname",
                "CN=Local Android Instrumentation",
                "-keyalg",
                "RSA",
                "-validity",
                "3650",
            )
            try:
                os.link(work / "test.p12", key)
            except FileExistsError:
                pass
        run(
            java("javac"),
            "-encoding",
            "UTF-8",
            "--release",
            "11",
            "-classpath",
            jar,
            "-d",
            "classes",
            *sorted(source.glob("*.java")),
        )
        run(
            _tool(tools, "d8"),
            "--lib",
            jar,
            "--min-api",
            "28",
            "--output",
            work,
            *sorted((work / "classes").rglob("*.class")),
        )
        run(
            _tool(tools, "aapt2"),
            "link",
            "-I",
            jar,
            "--manifest",
            source / "AndroidManifest.xml",
            "-o",
            "plain.apk",
        )
        with ZipFile(work / "plain.apk", "a", compression=ZIP_STORED) as archive:
            archive.write(work / "classes.dex", "classes.dex")
        run(_tool(tools, "zipalign"), "4", "plain.apk", "aligned.apk")
        sign = _tool(tools, "apksigner")
        run(sign, "sign", "--ks", key, "--ks-pass", "pass:android", "--out", "driver.apk", "aligned.apk")
        run(sign, "verify", "driver.apk")
        os.replace(work / "driver.apk", apk)
    return apk


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(message)s")
    from .device import cache_dir

    logging.getLogger(__name__).info("%s", build_apk(cache_dir()))
