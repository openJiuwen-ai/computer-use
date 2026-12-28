# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A short whole-window prefetch timeout can retry while the observation still has time."""

import os
import subprocess
from pathlib import Path

import pytest

CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
ROOT = Path(__file__).resolve().parents[2]
SOURCES = (
    ROOT / "os_adapter/windows/Sources/Read/NativeReadPrefetch.cs",
    ROOT / "os_adapter/windows/Sources/Read/NativeReadParentBoundary.cs",
    ROOT / "os_adapter/windows/Sources/Read/NativeReadChildRoute.cs",
)


@pytest.mark.skipif(not CSC.exists(), reason="The Framework C# compiler is required.")
def test_foreground_prefetch_keeps_visible_and_unknown_descendants_and_editor_text(tmp_path):
    program = tmp_path / "foreground.cs"
    binary = tmp_path / "foreground.exe"
    program.write_text(
        """
using System;
using System.Collections.Generic;
using ComputerUse.Windows;
static class Program
{
    static void Main()
    {
        if (NativeReadPrefetch.KeepForegroundBranch(0, true, false))
            throw new Exception("An entirely offscreen branch should not spend the foreground node budget.");
        if (!NativeReadPrefetch.KeepForegroundBranch(1, true, false) ||
            !NativeReadPrefetch.KeepForegroundBranch(0, true, true) ||
            !NativeReadPrefetch.KeepForegroundBranch(0, false, false) ||
            !NativeReadPrefetch.KeepForegroundBranch(0, null, false))
            throw new Exception("Keep the path to visible, focused and unknown descendants.");
        var row = new Dictionary<string, object> { { "ControlType", "ControlType.Text" }, { "Name", "caption" } };
        if (NativeReadPrefetch.ForegroundText(row, false, hasChildren: false))
            throw new Exception("A named static caption does not need another document range.");
        row.Remove("Name");
        if (!NativeReadPrefetch.ForegroundText(row, true, hasChildren: false))
            throw new Exception("An unnamed text provider may expose its caption only through a text range.");
        row["ControlType"] = "ControlType.Group";
        if (NativeReadPrefetch.ForegroundText(row, true, hasChildren: true))
            throw new Exception("A grouping TextChild range would repeat all its visible descendants.");
        row["Value.IsReadOnly"] = false;
        if (!NativeReadPrefetch.ForegroundText(row, true, hasChildren: true))
            throw new Exception("A composite editor remains a text source even if it has children.");
        row.Remove("Value.IsReadOnly");
        row["ControlType"] = "ControlType.Edit";
        row["Name"] = "Title";
        if (!NativeReadPrefetch.ForegroundText(row, false, hasChildren: false))
            throw new Exception("A labelled legacy editor still needs the text supplement.");
        row["ControlType"] = "ControlType.Document";
        if (!NativeReadPrefetch.ForegroundText(row, true, hasChildren: true))
            throw new Exception("Document text may be the only readable content.");
        row["ControlType"] = "ControlType.Custom";
        row["HasKeyboardFocus"] = true;
        if (!NativeReadPrefetch.ForegroundText(row, true, hasChildren: true))
            throw new Exception("A focused custom editor keeps selection and caret facts.");
    }
}
""",
        encoding="utf-8",
    )
    subprocess.run(
        [str(CSC), "/nologo", "/warnaserror+", f"/out:{binary}", str(program), *(str(path) for path in SOURCES)],
        check=True,
    )
    subprocess.run([str(binary)], check=True)


@pytest.mark.skipif(not CSC.exists(), reason="The Framework C# compiler is required.")
def test_short_prefetch_timeout_retries_only_while_observation_time_remains(tmp_path):
    program = tmp_path / "prefetch_retry.cs"
    binary = tmp_path / "prefetch_retry.exe"
    program.write_text(
        """
using System;
static class Program
{
    static int Main()
    {
        if (ComputerUse.Windows.NativeReadParentBoundary.NeedsLiveParent(50020, 50033))
            throw new Exception("Ordinary page content can reuse the prefetched Raw View parent.");
        if (!ComputerUse.Windows.NativeReadParentBoundary.NeedsLiveParent(50003, 50033))
            throw new Exception("Combo boundaries still need the live Raw View parent.");
        if (!ComputerUse.Windows.NativeReadPrefetch.Retry(365, 3500))
            throw new Exception("A short provider timeout still leaves time to retry the whole-window cache.");
        if (ComputerUse.Windows.NativeReadPrefetch.Retry(365, 1200) ||
            ComputerUse.Windows.NativeReadPrefetch.Retry(1800, 2000))
            throw new Exception("A slow or late prefetch failure must keep the per-node collection path.");
        if (ComputerUse.Windows.NativeReadChildRoutes.UsePrefetchedChildren(new object[0]) ||
            ComputerUse.Windows.NativeReadChildRoutes.UsePrefetchedChildren<object>(null) ||
            !ComputerUse.Windows.NativeReadChildRoutes.UsePrefetchedChildren(new object[] { "child" }))
            throw new Exception("An empty subtree child list must fall back to the live child route.");
        return 0;
    }
}
""",
        encoding="utf-8",
    )
    subprocess.run(
        [str(CSC), "/nologo", "/warnaserror+", f"/out:{binary}", str(program), *(str(path) for path in SOURCES)],
        check=True,
    )
    subprocess.run([str(binary)], check=True)
    cache = (ROOT / "os_adapter/windows/Sources/Read/NativeReadCache.cs").read_text(encoding="utf-8")
    start = cache.index("bool TryPrefetchedChildren")
    body = cache[start : cache.index("IEnumerable<UiaElement> CachedChildren")]
    assert "UsePrefetchedChildren(cached)" in body
