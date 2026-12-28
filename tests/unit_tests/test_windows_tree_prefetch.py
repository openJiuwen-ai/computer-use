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
    ROOT / "os_adapter/windows/Sources/Read/NativeReadObjectKeys.cs",
)


@pytest.mark.skipif(
    os.name != "nt" or not (ROOT / "os_adapter/windows/.build/computer-use-driver.exe").is_file(),
    reason="build the Windows driver first",
)
def test_ready_root_probes_wake_without_a_polling_interval():
    # Exercise the shipping Framework worker without querying any live UIA
    # provider. A sleep-based poll took >=10 ms even for a completed empty batch.
    script = """
$ErrorActionPreference = "Stop"
$driver = [Reflection.Assembly]::LoadFrom((Resolve-Path os_adapter/windows/.build/computer-use-driver.exe))
$flags = [Reflection.BindingFlags]'Instance,NonPublic,Public'
$type = $driver.GetType('ComputerUse.Windows.NativeRootProbe')
$probe = [Activator]::CreateInstance($type, $true)
$method = $type.GetMethod('Read', $flags)
$arguments = @([Threading.CancellationToken]::None, 5000, $false)
$request = [Activator]::CreateInstance($driver.GetType('ComputerUse.Windows.Request'), $flags, $null, $arguments, $null)
$windows = [Array]::CreateInstance($driver.GetType('ComputerUse.Windows.NativeWindowRecord'), 0)
$samples = for ($i = 0; $i -lt 13; $i++) {
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $roots = $method.Invoke($probe, @($windows, $request))
    $watch.Stop()
    if ($null -eq $roots -or $roots.Count -ne 0) { throw 'Expected an empty root batch' }
    $watch.Elapsed.TotalMilliseconds
}
if (($samples | Sort-Object)[6] -ge 9) { throw 'Paid a full poll interval on a ready root probe' }
"""
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], cwd=ROOT, check=True, timeout=12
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
        int live = 0, compared = 0;
        var keys = new NativeReadObjectKeys<object>(
            value => { live++; return "fresh"; }, () => "local", () => {},
            error => { throw error; }, (a, b) => { compared++; return false; });
        var first = new object();
        if (keys.Get(first, "7.2") != "7.2" || keys.Get(first) != "7.2" || live != 0)
            throw new Exception("A prefetched RuntimeId must not cause a second live query.");
        if (keys.Get(new object(), "7.2") != "local" || compared != 1 || live != 0)
            throw new Exception("Conflicting identities still need independent native comparison.");
        if (keys.Get(new object(), null) != "fresh" || live != 1)
            throw new Exception("A missing prefetched identity must keep the live fallback.");
        if (!NativeReadParentBoundary.CanReuseBody(IntPtr.Zero, false, false) ||
            NativeReadParentBoundary.CanReuseBody(new IntPtr(43), false, false) ||
            NativeReadParentBoundary.CanReuseBody(null, false, false))
            throw new Exception("A host HWND or missing handle must still follow the live boundary route.");
        if (NativeReadParentBoundary.CanReuseBody(IntPtr.Zero, true, false) ||
            NativeReadParentBoundary.CanReuseBody(IntPtr.Zero, false, true))
            throw new Exception("Reusing the boundary cannot bypass a restricted reference.");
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
        int live = 0, batches = 0, failures = 0;
        Func<object> first = () => { live++; return "current"; };
        Func<object[]> batch = () => { batches++; return new object[0]; };
        Action<Exception> fail = error => failures++;
        var probe = new System.Threading.Tasks.TaskCompletionSource<object>();
        probe.SetResult(null);
        var route = ComputerUse.Windows.NativeReadChildRoutes.Inspect(first, batch, fail, fail, initial: probe.Task);
        if (route.First != null || route.UseSnapshot || live != 0 || batches != 0)
            throw new Exception("The overlapping live probe already confirmed a leaf.");
        probe = new System.Threading.Tasks.TaskCompletionSource<object>();
        probe.SetResult("earlier");
        route = ComputerUse.Windows.NativeReadChildRoutes.Inspect(first, batch, fail, fail, initial: probe.Task);
        if (!route.ConflictingEmptyCache || !Equals(route.First, "current") || live != 1 || batches != 1)
            throw new Exception("Never reuse the early result to resolve a conflicting child cache.");
        probe = new System.Threading.Tasks.TaskCompletionSource<object>();
        probe.SetException(new InvalidOperationException());
        route = ComputerUse.Windows.NativeReadChildRoutes.Inspect(first, batch, fail, fail, initial: probe.Task);
        if (failures != 1 || !Equals(route.First, "current") || live != 2 || batches != 2)
            throw new Exception("A failed overlapping probe must retain the normal recovery route.");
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
