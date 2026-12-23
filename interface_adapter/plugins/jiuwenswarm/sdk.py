# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Resolve the plugin SDK without shadowing JiuwenSwarm's built-in Computer Use."""

import builtins
import sys
from importlib import import_module
from importlib.machinery import ModuleSpec, PathFinder, SourceFileLoader
from threading import Lock

from .backend import ROOT, _runtime_path

_PACKAGES = {"computer_use", "computer_use_mcp"}
_NAMESPACE = __package__ + "._bundled"
_PREFIX = _NAMESPACE + "."
_INIT_LOCK = Lock()


def _sdk_import(name, module_globals=None, module_locals=None, fromlist=(), level=0):
    # SDK modules use absolute imports, including lazy imports inside functions.
    # Only change the importing module's builtins, never the host interpreter's.
    if level == 0 and name.partition(".")[0] in _PACKAGES:
        if fromlist:
            return builtins.__import__(_PREFIX + name, module_globals, module_locals, fromlist, 0)
        import_module(_PREFIX + name)
        return sys.modules[_PREFIX + name.partition(".")[0]]
    return builtins.__import__(name, module_globals, module_locals, fromlist, level)


class _SdkSource(SourceFileLoader):
    def get_code(self, fullname):
        # Keep this generation immutable. Do not load a stale timestamp-based bytecode cache.
        return self.source_to_code(self.get_data(self.path), self.path)

    def exec_module(self, module):
        module.__builtins__ = {**vars(builtins), "__import__": _sdk_import}
        super().exec_module(module)


class _SdkFinder:
    """Last-resort finder for this generation's private SDK namespace only."""

    root = None

    @classmethod
    def find_spec(cls, fullname, path=None, target=None):
        if fullname == _NAMESPACE:
            return ModuleSpec(fullname, loader=None, is_package=True)
        if not fullname.startswith(_PREFIX):
            return None
        parts = fullname.removeprefix(_PREFIX).split(".")
        if parts[0] not in _PACKAGES or not all(part.isidentifier() for part in parts):
            return None
        directory = cls.root.joinpath(*parts[:-1])
        spec = PathFinder.find_spec(fullname, [str(directory)], target)
        if spec and isinstance(spec.loader, SourceFileLoader):
            spec.loader = _SdkSource(fullname, spec.origin)
        if spec and spec.submodule_search_locations is not None:
            # Ensure lazy submodules also receive the package-local absolute import hook.
            spec.submodule_search_locations = []
        return spec


def release_imports():
    with _INIT_LOCK:
        if _SdkFinder in sys.meta_path:
            sys.meta_path.remove(_SdkFinder)


def sdk_module(name):
    """Import from the active plugin generation, or the source checkout in development."""
    with _INIT_LOCK:
        if _SdkFinder.root is None:
            _SdkFinder.root = _runtime_path(ROOT)
        if _SdkFinder.root is not None and _SdkFinder not in sys.meta_path:
            sys.meta_path.append(_SdkFinder)
    return import_module(_PREFIX + name if _SdkFinder.root is not None else name)
