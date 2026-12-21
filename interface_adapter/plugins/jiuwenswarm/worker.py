# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Start a private SDK worker with either Python or WorkSwarm's frozen launcher."""

import os
import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.dont_write_bytecode = True
    if sys.platform in ("darwin", "win32"):
        from computer_use.paths import bind_packaged_driver

        bind_packaged_driver(os.environ.pop("CUA_WORKER_DRIVER"), os.environ.pop("CUA_WORKER_DRIVER_SHA256"))
    runpy.run_module("computer_use_mcp.runtime", run_name="__main__", alter_sys=True)
