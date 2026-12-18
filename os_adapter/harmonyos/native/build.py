# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Build the device-side ARM64 UITest extensions. No HAP or signing keys."""

import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "src/computer_use_harmonyos"


def mac_tools(work):
    # Some trimmed DevEco installations retain the OHOS sysroot but omit LLVM.
    # Use the Xcode libc++ headers for the target's musl and libc++ ABI.
    sdk_path = subprocess.check_output(["/usr/bin/xcrun", "--show-sdk-path"], text=True).strip()
    headers = Path(sdk_path) / "usr/include/c++/v1"
    config = work / "config.h"
    config.write_text(
        "#include <__config_site>\n"
        "#undef _LIBCPP_HAS_MUSL_LIBC\n#define _LIBCPP_HAS_MUSL_LIBC 1\n"
        "#undef _LIBCPP_HAS_VENDOR_AVAILABILITY_ANNOTATIONS\n#define _LIBCPP_HAS_VENDOR_AVAILABILITY_ANNOTATIONS 0\n"
        "#undef _LIBCPP_ABI_NAMESPACE\n#define _LIBCPP_ABI_NAMESPACE __h\n"
    )
    compiler = [
        "/usr/bin/clang++",
        "--target=aarch64-linux-musl",
        "-isystem",
        headers,
        "-include",
        config,
        "-D__OHOS__",
    ]
    linker = shutil.which("ld.lld")
    if linker:
        return compiler, [linker]
    rustc = shutil.which("rustc") or Path.home() / ".cargo/bin/rustc"
    root = Path(subprocess.check_output([rustc, "--print", "sysroot"], text=True).strip())
    linker = next((root / "lib/rustlib").glob("*-apple-darwin/bin/rust-lld"))
    return compiler, [linker, "-flavor", "gnu"]


def build(sdk, work, name):
    native = sdk / "default/openharmony/native"
    sysroot = native / "sysroot"
    lib = sysroot / "usr/lib/aarch64-linux-ohos"
    tools = native / "llvm/bin"
    if not (lib / "libnative_display_manager.so").exists():
        raise SystemExit("Set DEVECO_SDK_HOME to the DevEco Studio sdk directory with the HarmonyOS native SDK.")
    if sys.platform == "darwin" and not (tools / "clang++").exists():
        compiler, linker = mac_tools(work)
    else:
        compiler = [tools / "clang++", "--target=aarch64-linux-ohos"]
        linker = [tools / "ld.lld"]
    obj = work / f"{name}.o"
    output = OUTPUT / f"{name}.arm64.so"
    # UITest already loads the system DisplayManager and its C++ runtime.
    # Resolve those dependencies inside that process, without shipping a second runtime.
    subprocess.run(
        [
            *compiler,
            f"--sysroot={sysroot}",
            "-isystem",
            sysroot / "usr/include/aarch64-linux-ohos",
            "-std=c++17",
            "-Os",
            "-fno-exceptions",
            "-fno-rtti",
            "-fPIC",
            "-fvisibility=hidden",
            "-ffunction-sections",
            "-fdata-sections",
            "-Wno-unknown-attributes",
            "-Wno-availability",
            "-c",
            HERE / f"{name}.cpp",
            "-o",
            obj,
        ],
        check=True,
    )
    subprocess.run(
        [
            *linker,
            "-shared",
            "-s",
            "-z",
            "now",
            "-z",
            "relro",
            "--gc-sections",
            "-L",
            lib,
            lib / "crti.o",
            obj,
            "--no-as-needed",
            *(["-lnative_display_manager", "-lz"] if name == "frame" else []),
            "-lc",
            lib / "crtn.o",
            "-o",
            work / output.name,
        ],
        check=True,
    )
    shutil.copyfile(work / output.name, output)
    logging.getLogger(__name__).info("%s", output)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(message)s")
    sdk_root = Path(os.environ.get("DEVECO_SDK_HOME", Path(os.environ.get("DEVECO_HOME", ".")) / "sdk"))
    with tempfile.TemporaryDirectory() as directory:
        for module in ("frame", "touch"):
            build(sdk_root, Path(directory), module)
