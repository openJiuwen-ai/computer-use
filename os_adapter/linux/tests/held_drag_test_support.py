# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Load the Linux backend under test without changing the module search path."""

import importlib.util
import sys
from pathlib import Path


def load_linux_source():
    """Reuse the same source package or load it explicitly for child fixtures."""
    name = "computer_use_linux"
    package = Path(__file__).resolve().parents[1] / "src" / name
    initializer = package / "__init__.py"
    loaded = sys.modules.get(name)
    if loaded is not None:
        if Path(loaded.__file__).resolve() != initializer:
            raise RuntimeError("Linux tests have already loaded a different backend source.")
        return loaded
    spec = importlib.util.spec_from_file_location(
        name, initializer, submodule_search_locations=[str(package)]
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load the Linux backend source for held-drag tests.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
