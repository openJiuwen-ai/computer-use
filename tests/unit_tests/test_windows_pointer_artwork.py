# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import math
import os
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
using System.Drawing.Imaging;
using System.IO;
using ComputerUse.Windows;

static class RenderProbe
{
    static void Render(string path, float scale, Point orientation, bool arrow, double elapsed, bool task = false)
    {
        int center = (int)Math.Ceiling(AgentPointerArtwork.Bounds.Right * scale);
        using (var image = new Bitmap(center * 2, center * 2, PixelFormat.Format32bppPArgb))
        using (var graphics = Graphics.FromImage(image))
        {
            graphics.TranslateTransform(center, center);
            graphics.ScaleTransform(scale, scale);
            AgentPointerArtwork.Draw(graphics, orientation, arrow, elapsed, 1, false, false, task);
            image.Save(path, ImageFormat.Png);
        }
    }

    static void Main(string[] args)
    {
        var screen = new Rectangle(0, 0, 800, 600);
        var screens = new[] { screen };
        var corner = new Point(799, 599);
        var state = new AgentPointerVisualState();
        bool hidden = state.Arrow(1, true, corner, corner);
        bool shown = state.Arrow(1, false, corner, corner);
        if (!hidden || shown || state.Arrow(1, true, corner, corner) ||
            state.Arrow(2, true, Point.Empty, corner) || state.Arrow(2, true, corner, corner) ||
            !state.Arrow(3, true, corner, corner))
            throw new Exception("User handoff or system cursor visibility failed");

        for (int i = 1; i < args.Length; i++)
        {
            int percent = Int32.Parse(args[i]);
            float scale = percent / 100f * (float)AgentPointerAssets.DisplayScale;
            var normal = AgentPointerArtwork.Orientation(Point.Empty, scale, screens);
            var inward = AgentPointerArtwork.Orientation(corner, scale, screens);
            var both = new[] { screen, new Rectangle(800, 0, 800, 600) };
            if (normal != new Point(1, 1) || inward != new Point(-1, -1) ||
                AgentPointerArtwork.Orientation(new Point(799, 300), scale, both) != normal ||
                AgentPointerArtwork.Orientation(new Point(799, 300), scale, screens) != new Point(-1, 1) ||
                AgentPointerArtwork.Orientation(new Point(400, 599), scale, screens) != new Point(1, -1))
                throw new Exception("Unexpected screen-edge orientation");
            var path = Path.Combine(args[0], percent.ToString());
            Render(path + ".png", scale, normal, hidden, 1);
            Render(path + "-corner.png", scale, inward, hidden, 1);
            Render(path + "-ring.png", scale, normal, shown, .1);
            Render(path + "-idle.png", scale, normal, shown, 1);
            Render(path + "-task.png", scale, normal, shown, 120, true);
            Render(path + "-hidden.png", scale, normal, hidden, 120, true);
        }
    }
}
"""


@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows GDI+")
def test_virtual_pointer_rendering_and_system_cursor_handoff(tmp_path):
    compiler = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    if not compiler.is_file():
        pytest.skip("requires the Windows backend C# compiler")
    preview = ROOT / "os_adapter/windows/Sources/Preview"
    probe = tmp_path / "RenderProbe.cs"
    probe.write_text(RENDER_PROBE, encoding="utf-8")
    executable = tmp_path / "RenderProbe.exe"
    compile_probe = [
        compiler,
        "/nologo",
        "/platform:x64",
        "/reference:System.Drawing.dll",
        f"/out:{executable}",
        probe,
        preview / "AgentPointerArtwork.cs",
        preview / "AgentPointerAssets.cs",
    ]
    scales = (100, 125, 150, 200)
    for command in (compile_probe, [executable, tmp_path, *map(str, scales)]):
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW, check=False
        )
        assert result.returncode == 0, result.stdout + result.stderr

    for percent in scales:
        scale = percent / 100 * 1.17
        with Image.open(tmp_path / f"{percent}-idle.png") as idle:
            assert idle.getbbox() is None
        with Image.open(tmp_path / f"{percent}-task.png") as marker:
            center = marker.width // 2
            assert marker.getbbox() is not None
            assert marker.getpixel((center, center))[3] == 0
        with Image.open(tmp_path / f"{percent}-hidden.png") as arrow, Image.open(tmp_path / f"{percent}.png") as original:
            assert arrow.tobytes() == original.tobytes()
        with Image.open(tmp_path / f"{percent}-ring.png") as ring:
            center = ring.width // 2
            assert ring.getpixel((center, center))[3] == 0
            red, green, blue, alpha = max((ring.getpixel((x, center)) for x in range(center)), key=lambda rgba: rgba[3])
            assert blue > green > red and alpha >= 60
            left, top, right, bottom = ring.getbbox()
            assert max(abs(left + right - 2 * center), abs(top + bottom - 2 * center)) <= 2
            assert 10 * scale <= right - left <= 15 * scale
        for suffix in ("", "-corner"):
            with Image.open(tmp_path / f"{percent}{suffix}.png") as image:
                assert image.width == image.height == center * 2
                if suffix:
                    image = image.transpose(Image.Transpose.ROTATE_180)
                # The tip stays at the click coordinate. The entire body fits
                # on screen even when the hotspot is the last physical pixel.
                left, top, right, bottom = image.getchannel("A").point(lambda a: 255 if a > 100 else 0).getbbox()
                assert max(abs(left - center), abs(top - center)) <= 2
                assert 14 * scale <= right - center <= 18 * scale
                assert 14 * scale <= bottom - center <= 18 * scale
                assert not image.crop((0, 0, center - 2, center - 2)).getbbox()
                # Check continuity of the SVG's dark diagonal rim, excluding its rounded tips.
                background = Image.new("RGB", image.size, "white")
                background.paste(image, mask=image.getchannel("A"))
                luminance = background.convert("L")
                coverage = []
                for x in range(math.ceil(3 * scale), math.floor(10 * scale) + 1):
                    edge = round(center + 0.296 * scale + (x - 0.295 * scale) * 6.304 / 14.465)
                    coverage.append(
                        sum(max(0, 220 - luminance.getpixel((center + x, y))) for y in range(edge - 3, edge + 4))
                    )
                assert min(coverage) >= 15, (percent, coverage)
                assert max(abs(a - b) for a, b in pairwise(coverage)) < 110, (percent, coverage)
