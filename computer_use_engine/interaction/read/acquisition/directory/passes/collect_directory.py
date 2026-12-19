# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Collect directory."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.read.acquisition.directory.model import DirectoryPlan
from computer_use.native.query.directory import SurfaceReadProfile, surfaces_query
from computer_use.pipeline import Contract, Effect, Pass

if TYPE_CHECKING:
    from typing import Awaitable, Callable

    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import Control
    from computer_use.protocol.records import NativeDirectory as DirectoryFacts


async def _windows_catalogue(port: NativePort, plan: DirectoryPlan) -> DirectoryFacts:
    """Join an older driver's application and visual directories under one read lease."""
    lease = plan.read
    name = plan.query["appName"]
    directory = await port.directory(lease.token, lease.target, {"kind": "applications"}, lease.remaining())
    reasons = [*directory["stopReasons"], "Driver lacks nativeWindowCatalogue. Foreground state is unknown."]
    rows = []
    observed = dict(directory["observed"])
    for app in directory["applications"]:
        names = (app["displayName"], app.get("identifier"), *app.get("aliases", ()))
        if not app["isRunning"] or not any(value and value.casefold() == name.casefold() for value in names):
            continue
        query = surfaces_query(
            app["id"], profile=SurfaceReadProfile.VISUAL, capabilities=port.connection.capabilities,
        )
        try:
            facts = await port.directory(lease.token, lease.target, query, lease.remaining())
        except ComputerUseError as error:
            if error.code not in (
                "stale_target", "observation_unavailable", "observation_incomplete", "permission_required",
            ):
                raise
            reasons.append(f"Window metadata unavailable for one matching instance ({error.code}).")
            continue
        reasons.extend(facts["stopReasons"])
        observed["completedAt"] = max(observed["completedAt"], facts["observed"]["completedAt"])
        # Surface directories can include another process's owned popup.
        # Keep only the original application/window/instance relationships.
        expected = {(item["window"], item["selector"]) for item in app.get("windows", ())}
        for item in facts["surfaces"]:
            identity = (item["window"], item["instance"])
            if identity in expected:
                expected.remove(identity)
                rows.append({"selector": app["id"], "window": item, "appIsForeground": None})
        if expected:
            reasons.append("Some matching windows changed during metadata collection.")
    return {
        "kind": "windowCatalogue", "platform": "windows", "session": directory["session"], "observed": observed,
        "appName": name, "windows": rows, "stopReasons": list(dict.fromkeys(reasons)),
    }


def create(*, port: NativePort) -> Callable[[DirectoryPlan, Control], Awaitable[DirectoryFacts]]:
    async def collect(plan: DirectoryPlan, control: Control) -> DirectoryFacts:
        """Read the requested catalogue within the operation's remaining query budget."""
        if plan.query["kind"] == "windowCatalogue":
            platform, features = port.connection.platform, port.connection.capabilities
            needs_directory = platform == "windows" and "nativeWindowCatalogue" not in features
            isolated = "nativeReadIsolation" in features or "nativeVisualSurfaceQuery" in features
            if needs_directory and "nativeDirectory" in features and isolated:
                return await _windows_catalogue(port, plan)
            if platform not in ("macos", "windows") or "nativeWindowCatalogue" not in features:
                raise local_failure(
                    "this backend does not provide a metadata-only visible window catalogue", "unsupported_operation",
                )
        return await port.directory(plan.read.token, plan.read.target, plan.query, plan.read.remaining())

    return collect


stage = Pass.factory(
    name="collect_directory",
    factory=create,
    contract=Contract(DirectoryPlan, dict, {Effect.QUERY}),
)
