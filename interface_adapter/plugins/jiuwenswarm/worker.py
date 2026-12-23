# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Start a private SDK worker with either Python or WorkSwarm's frozen launcher."""

import os
import runpy
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def _load_package(name):
    # A frozen interpreter may already have a different SDK on its search path.
    # Resolve only the two package roots in this dedicated worker.
    source = Path(__file__).resolve().parent / name / "__init__.py"
    spec = spec_from_file_location(name, source)
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    _load_package("computer_use")
    _load_package("computer_use_mcp")
    if sys.platform in ("darwin", "win32"):
        from computer_use.paths import bind_packaged_driver

        bind_packaged_driver(os.environ.pop("CUA_WORKER_DRIVER"), os.environ.pop("CUA_WORKER_DRIVER_SHA256"))
    runpy.run_module("computer_use_mcp.runtime", run_name="__main__", alter_sys=True)
