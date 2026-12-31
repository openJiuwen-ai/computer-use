# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Install and smoke-test the Python runtime shared by both desktop installers."""

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def install_packages(binary, site, wheel, *, arch=None):
    uv = shutil.which("uv")
    if not uv:
        raise FileNotFoundError("Building the desktop installer requires uv.")
    options = []
    env = os.environ.copy()
    if arch:
        # Match the app's minimum macOS, even on a newer build host (e.g. orjson ships a separate macOS 15 wheel).
        target = "aarch64" if arch == "arm64" else "x86_64"
        options = ["--python-platform", f"{target}-apple-darwin"]
        env["MACOSX_DEPLOYMENT_TARGET"] = "14.0"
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
            "--constraints",
            Path(__file__).with_name("desktop_constraints.txt"),
            *options,
            f"{wheel}[desktop,agent]",
        ],
        check=True,
        env=env,
    )
    for directory in ("Scripts", "bin"):
        if (site / directory).is_dir():
            shutil.rmtree(site / directory)
    # uv may copy a developer's cached bytecode (including other Python versions) along with wheel contents.
    for cache in site.rglob("__pycache__"):
        shutil.rmtree(cache)
    with tempfile.TemporaryDirectory() as work:
        subprocess.run([binary, "-I", "-B", Path(__file__).resolve(), site], cwd=work, check=True)


def check_imports(site):
    """Verify the launcher's isolated interpreter and lazy desktop imports."""
    import importlib

    if not (sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_user_site):
        raise RuntimeError("The desktop interpreter must run with -I -B and user site packages disabled.")
    for name in ("computer_use_agent.cli.live", "computer_use_agent.cli.async_session", "computer_use"):
        source = Path(importlib.import_module(name).__file__)
        if not source.is_relative_to(site):
            raise RuntimeError(f"{name} loaded from {source} outside the bundled packages at {site}.")
    eager = {"openjiuwen", "mcp"}.intersection(sys.modules)
    if eager:
        raise RuntimeError(f"Desktop startup imported background dependencies too early: {sorted(eager)}")
    for name in (
        "numpy",
        "sherpa_onnx",
        "onnxruntime",
        "httpx",
        "webrtcvad",
        "websockets.asyncio.client",
        "python_socks.async_.asyncio",
    ):
        importlib.import_module(name)
    if sys.platform == "win32":
        from computer_use.paths import installed_backend_unavailable_reason

        for name in ("sounddevice", "win32job"):
            importlib.import_module(name)
        if "pywin32_bootstrap" not in sys.modules:
            raise RuntimeError("The embedded Windows interpreter did not load pywin32.pth.")
        reason = installed_backend_unavailable_reason()
        if reason is not None:
            raise RuntimeError(f"The bundled Windows driver is unavailable: {reason}")


async def check_runtime(site):
    """Launch the bundled MCP server without a provider or desktop input."""
    check_imports(site)

    from computer_use_agent import ComputerUseAgent
    from computer_use_agent.cli.config import build

    model, config = build(
        {"model": "test", "api_key": "offline", "api_base": "http://127.0.0.1:1/v1", "allow_global_input": False},
        workspace=Path.cwd(),
    )
    async with ComputerUseAgent(model, config=config) as agent:
        connection = agent.toolkit.connection
        if connection.config.args[:2] != ("-I", "-B"):
            raise RuntimeError("The bundled MCP server must start with -I -B.")
        connection.config.env["COMPUTER_USE_LOG_DIR"] = str(Path.cwd() / "sdk")
        await connection.start()
        tools = await connection.session.list_tools()
        missing = {"computer_use", "computer_use_reset"}.difference(tool.name for tool in tools.tools)
        if missing:
            raise RuntimeError(f"The bundled MCP server is missing tools: {sorted(missing)}")
        code = "import sys\nprint(sys.flags.isolated, sys.flags.dont_write_bytecode)"
        result = await connection.call("computer_use", {"code": code})
        if result.isError or not result.content or getattr(result.content[0], "text", "").strip() != "1 1":
            raise RuntimeError(f"MCP worker isolation check expected '1 1', received {result.content!r}")


if __name__ == "__main__":
    asyncio.run(check_runtime(Path(sys.argv[1])))
