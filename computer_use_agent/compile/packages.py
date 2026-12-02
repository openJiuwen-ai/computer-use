# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Synchronous Python view of the locally published, independently checked method snapshots."""

from inspect import Parameter, Signature
from pathlib import Path

from . import calc, worker, workflow
from .library import Library


class CompiledMethodError(RuntimeError):
    """The worker's outcome, including any partial effects, is available as result."""

    def __init__(self, result):
        super().__init__(result["detail"])
        self.result = result


class _PackageClass(type):
    def __getattr__(cls, name):
        if name.startswith("_"):
            raise AttributeError(name)
        artifact = cls._library.lookup(f"{cls._package}.{name}")
        if artifact is None:
            raise AttributeError(f"No published method {cls.__name__}.{name}")
        # Capturing a method pins its immutable revision, including its input schema.
        # A later attribute lookup on the same class or instance sees the new revision.
        definition = artifact.definition
        is_calc = definition["acceptance"] == calc.ACCEPTANCE
        spec = cls._library.method_info(artifact)

        def method(_instance, /, **parameters):
            if is_calc:
                parameters = calc.normalize_parameters(parameters)
            else:
                if workflow.SCOPE in parameters:
                    raise ValueError("Supply the function's declared inputs")
                parameters = artifact.parameters({**parameters, workflow.SCOPE: definition["id"]})
            bundle = {"manifest": artifact.manifest, "source": artifact.source.decode(), "definition": definition}
            if is_calc:
                result = worker.run_worker(_instance._computer, "run", bundle, parameters)
            else:
                result = workflow.run_worker(_instance._computer, bundle, parameters)
            if result.get("status") != "succeeded":
                raise CompiledMethodError(result)
            if result.get("effect") not in {"none", "confirmed"} or not workflow.confirmed(
                artifact, parameters, result
            ):
                raise CompiledMethodError(
                    {
                        **result,
                        "status": "unconfirmed",
                        "effect": "unknown",
                        "detail": "The worker did not verify the requested outcome",
                    }
                )
            return result.get("value")

        method.__name__ = name
        method.__qualname__ = f"{cls.__name__}.{name}"
        method.__doc__ = spec["intent"]
        method.__module__ = cls.__module__
        method.__version__ = definition["version"]
        method.__signature__ = Signature(
            [
                Parameter("_instance", Parameter.POSITIONAL_ONLY),
                *(Parameter(arg, Parameter.KEYWORD_ONLY) for arg in spec["parameters"]),
            ]
        )
        return method

    def __dir__(cls):
        prefix = cls._package + "."
        return sorted(
            set(super().__dir__())
            | {name.removeprefix(prefix) for name in cls._library.entries() if name.startswith(prefix)}
        )


class PublishedApp(metaclass=_PackageClass):
    """Bind a library app to an existing Computer without opening or selecting a window."""

    def __init_subclass__(cls, *, module_file):
        super().__init_subclass__()
        package = Path(module_file).resolve().parent
        cls._package = package.name
        cls._library = Library(package.parent.parent)

    def __init__(self, computer):
        self._computer = computer

    def __getattr__(self, name):
        method = _PackageClass.__getattr__(type(self), name)
        return method.__get__(self, type(self))

    def __dir__(self):
        return sorted(set(super().__dir__()) | set(dir(type(self))))
