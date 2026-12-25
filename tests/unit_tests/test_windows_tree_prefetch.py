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
