# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import runpy
import struct
import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest
from computer_use_native_tools import backend_artifacts, read_engine_build

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def capture_wheel(monkeypatch):
    setuptools = pytest.importorskip("setuptools")
    for name in ("BACKEND_ARCHIVE", "BACKEND_DIR", "SDK_NATIVE_ARCHIVE"):
        monkeypatch.delenv(f"COMPUTER_USE_{name}", raising=False)

    def load():
        arguments = {}
        monkeypatch.setattr(setuptools, "setup", lambda **kwargs: arguments.update(kwargs))
        runpy.run_path(str(ROOT / "setup.py"))
        distribution = setuptools.Distribution(arguments)
        wheel = distribution.get_command_obj("bdist_wheel")
        wheel.ensure_finalized()
        return distribution, wheel

    return load


def driver_archive(directory, target, member):
    data = b"driver fixture"
    members = [member]
    if target.startswith("macos-"):
        members.append(member.rsplit("/MacOS/", 1)[0] + "/Info.plist")
    elif target == "windows-x86_64":
        members.extend((
            "os_adapter/windows/.build/computer-use-capture.exe",
            "os_adapter/windows/.build/computer-use-child-session.exe",
            "os_adapter/windows/.build/Interop.NativeUIA.dll",
        ))
    manifest = {
        "format": backend_artifacts.FORMAT,
        "target": target,
        "protocol": backend_artifacts.protocol_version(ROOT),
        "fingerprint": backend_artifacts.fingerprint(ROOT, target),
        "files": {name: {"sha256": backend_artifacts.sha256(data), "mode": 0o755} for name in members},
    }
    archive = directory / "driver.zip"
    with ZipFile(archive, "w") as output:
        output.writestr("backend.json", backend_artifacts.canonical(manifest))
        for name in members:
            output.writestr(name, data)
    return archive


def test_source_rust_build_failure_is_reported(capture_wheel, monkeypatch, tmp_path, caplog):
    distribution, _ = capture_wheel()
    command = distribution.get_command_obj("build_ext")
    command.ensure_finalized()
    command.build_lib = str(tmp_path / "build")
    extension = distribution.ext_modules[0]

    def fail(_root, _destination):
        raise subprocess.CalledProcessError(1, ["cargo", "build"])

    monkeypatch.setitem(command.build_extension.__globals__["READ_ENGINE"], "build_read_engine", fail)
    with pytest.raises(subprocess.CalledProcessError) as error:
        command.build_extension(extension)
    assert not extension.optional
    assert str(error.value) in caplog.text
    assert "Rust accessibility engine" in caplog.text
    assert "Build environment:" in caplog.text
    assert "Python:" in caplog.text and "cargo:" in caplog.text


def test_editable_install_leaves_rust_to_explicit_build(capture_wheel, monkeypatch, tmp_path):
    distribution, _ = capture_wheel()
    command = distribution.get_command_obj("build_ext")
    command.ensure_finalized()
    command.build_lib = str(tmp_path / "build")
    command.editable_mode = True

    def fail(_root, _destination):
        raise RuntimeError("Rust compiler unavailable during editable install")

    monkeypatch.setitem(command.build_extension.__globals__["READ_ENGINE"], "build_read_engine", fail)
    command.run()
    assert not command.get_outputs()
    assert distribution.has_ext_modules()


@pytest.mark.parametrize(("target", "member", "platform_tag"), [
    ("macos-x86_64", "os_adapter/macos/.build/Jiuwen CUA.app/Contents/MacOS/computer-use-driver", "macosx_14_0_x86_64"),
    ("linux-x86_64", "os_adapter/linux/.build/driver-0.0.1-py3-none-any.whl", "linux_x86_64"),
    ("windows-x86_64", "os_adapter/windows/.build/computer-use-driver.exe", "win_amd64"),
])
def test_wheel_uses_archived_read_engine_abi(capture_wheel, monkeypatch, tmp_path, target, member, platform_tag):
    sdk_native = runpy.run_path(str(ROOT / "scripts/sdk_native.py"))
    build = read_engine_build.build_for(target, "cp311")
    extension = tmp_path / build.filename
    extension.write_bytes(b"read engine fixture")
    notice = read_engine_build.notice_path(extension)
    notice.parent.mkdir()
    notice.write_bytes(b"generated third-party license fixture")
    archive = tmp_path / "engine.zip"
    sdk_native["write_archive"](ROOT, build, extension, archive)
    driver = driver_archive(tmp_path, target, member)
    monkeypatch.setenv("COMPUTER_USE_PACKAGE_ONLY", "1")
    monkeypatch.setenv("COMPUTER_USE_BACKEND_ARCHIVE", str(driver))
    monkeypatch.setenv("COMPUTER_USE_SDK_NATIVE_ARCHIVE", str(archive))

    distribution, wheel = capture_wheel()
    assert not wheel.root_is_pure
    assert wheel.get_tag() == ("cp311", "abi3", platform_tag)
    assert build.filename == ("_ax_read.pyd" if target.startswith("windows") else "_ax_read.abi3.so")
    command = distribution.get_command_obj("build_ext")
    command.ensure_finalized()
    command.build_lib = str(tmp_path / "build")
    command.build_extension(distribution.ext_modules[0])
    installed = Path(command.get_ext_fullpath(distribution.ext_modules[0].name))
    assert installed.name == build.filename
    assert installed.read_bytes() == extension.read_bytes()
    assert read_engine_build.notice_path(installed).read_bytes() == notice.read_bytes()


@pytest.mark.parametrize(("offset", "loads"), [(56, True), (60, False)])
def test_macos_library_needs_an_aligned_string_table(tmp_path, offset, loads):
    # A 64-bit Mach-O header and its one load command, LC_SYMTAB. macOS 27.3 loads no library whose string table is not
    # at a multiple of 8; the earlier systems a release may be built on do.
    library = tmp_path / "_ax_read.abi3.so"
    header = struct.pack("<8I", 0xFEEDFACF, 0x0100000C, 0, 6, 1, 24, 0, 0)
    library.write_bytes(header + struct.pack("<6I", 2, 24, 56, 0, offset, 8) + bytes(16))

    if loads:
        read_engine_build.check_string_table(library)
    else:
        with pytest.raises(RuntimeError, match="multiple of 8"):
            read_engine_build.check_string_table(library)
