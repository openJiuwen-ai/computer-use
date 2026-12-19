# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import math
import os
import re
import shutil
import subprocess
import sys
from itertools import pairwise
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
RENDER_PROBE = """
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using ComputerUse.Windows;

static class RenderProbe
{
    static void VerifyFeedback(Graphics graphics)
    {
        graphics.TranslateTransform(20, 20);
        if (AgentPointerArtwork.Feedback(graphics, false, -1, 1, "left", null, false, .50) >= 1 ||
            AgentPointerArtwork.Feedback(graphics, false, .245, 2, "right", null, false, -1) >= 1 ||
            AgentPointerArtwork.Feedback(graphics, false, .065, 0, "left", null, false, -1) != 1 ||
            AgentPointerArtwork.Feedback(graphics, false, .065, 1, "left", "down", false, -1) != 1 ||
            AgentPointerArtwork.Feedback(graphics, true, .065, 1, "left", null, false, -1) != 1)
            throw new InvalidOperationException("Unexpected hold, second click, release, scroll or reduced motion scale");
    }

    static void Main(string[] args)
    {
        for (int i = 1; i < args.Length; i++)
        {
            int dpiPercent = Int32.Parse(args[i]);
            float scale = dpiPercent / 100f;
            int size = (int)Math.Ceiling(AgentPointerAssets.Size.Width * scale) + 1;
            using (var image = new Bitmap(size, size, PixelFormat.Format32bppPArgb))
            using (var graphics = Graphics.FromImage(image))
            {
                graphics.SmoothingMode = SmoothingMode.AntiAlias;
                graphics.InterpolationMode = InterpolationMode.HighQualityBicubic;
                graphics.ScaleTransform(scale, scale);
                AgentPointerAssets.Draw(graphics);
                image.Save(Path.Combine(args[0], dpiPercent + ".png"), ImageFormat.Png);
                VerifyFeedback(graphics);
            }
        }
    }
}
"""


def build_and_run(tmp_path, sources, *args, resources=()):
    executable = tmp_path / "RenderProbe.exe"
    if sys.platform == "win32":
        compiler = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if not compiler.is_file():
            pytest.skip("requires the Windows backend C# compiler")
        runner, flags = [], subprocess.CREATE_NO_WINDOW
        compile_probe = [compiler, "-nologo", "-platform:x64"]
    else:
        if not shutil.which("mcs") or not shutil.which("mono"):
            pytest.skip("requires Mono and libgdiplus or Windows .NET Framework")
        runner, flags = ["mono"], 0
        compile_probe = ["mcs", "-sdk:4.8", "-langversion:5"]

    compile_probe.extend(
        [
            "-reference:System.Drawing.dll",
            "-reference:System.Web.Extensions.dll",
            "-reference:System.Windows.Forms.dll",
            "-nowarn:0649",  # Native fields filled only on a Win32 desktop
            "-warnaserror+",
            f"-out:{executable}",
            *(f"-resource:{path},AgentPointer.{path.name}" for path in resources),
            *sources,
        ]
    )
    for command in (compile_probe, [*runner, executable, *args]):
        result = subprocess.run(
            command,
            capture_output=True,
            encoding="locale",
            errors="replace",
            timeout=30,
            creationflags=flags,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr


def test_bounded_publisher_text_cues_and_all_scales(tmp_path, monkeypatch):
    monkeypatch.delenv("COMPUTER_USE_POINTER", raising=False)
    source = ROOT / "os_adapter/windows/Sources"
    assets = ROOT / "os_adapter/assets/agent-pointer"
    build_and_run(
        tmp_path,
        [
            *sorted((ROOT / "tests/native/agent_pointer").glob("*.cs")),
            *sorted((source / "AgentPointer").glob("*.cs")),
            source / "Preview/DesktopDecorationWindow.cs",
            source / "Contracts/Wire.cs",
            source / "Contracts/NativeActivity.cs",
            source / "Contracts/NativeExecutionHealth.cs",
            source / "Runtime/NativeChildProcess.cs",
        ],
        resources=[assets / "roles.json", *sorted((assets / "glyphs").glob("*.png"))],
    )


def test_virtual_pointer_diagonal_has_continuous_coverage(tmp_path):
    preview = ROOT / "os_adapter/windows/Sources/AgentPointer"
    probe = tmp_path / "RenderProbe.cs"
    probe.write_text(RENDER_PROBE, encoding="utf-8")
    scales = (100, 125, 150, 200)
    build_and_run(
        tmp_path,
        [probe, preview / "AgentPointerArtwork.cs", preview / "AgentPointerAssets.cs"],
        tmp_path,
        *map(str, scales),
    )

    # Follow the straight upper wing, excluding the nose and the returning edge at the wingtip.
    svg = (ROOT / "os_adapter/assets/agent-pointer/cursor.svg").read_text(encoding="utf-8")
    edge = re.search(r'id="shape" d="M ([\d.]+) ([\d.]+)\s+L ([\d.]+) ([\d.]+)', svg)
    assert edge is not None
    start_x, start_y, end_x, end_y = map(float, edge.groups())
    for percent in scales:
        scale = percent / 100
        canvas_pixels = math.ceil(50.4 * scale) + 1
        with Image.open(tmp_path / f"{percent}.png") as pointer:
            assert pointer.size == (canvas_pixels, canvas_pixels)
            background = Image.new("RGBA", pointer.size, "white")
            background.alpha_composite(pointer.convert("RGBA"))
        luminance = background.convert("L")
        coverage = []
        for x in range(math.ceil((start_x + 2) * scale), math.floor((end_x - 4) * scale) + 1):
            edge_y = start_y * scale + (x + 0.5 - start_x * scale) * (end_y - start_y) / (end_x - start_x)
            coverage.append(
                sum(max(0, 220 - luminance.getpixel((x, y))) for y in range(round(edge_y) - 3, round(edge_y) + 4))
            )
        assert min(coverage) >= 15, (percent, coverage)
        assert max(abs(a - b) for a, b in pairwise(coverage)) < 110, (percent, coverage)
