# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.interaction.read.acquisition.facts.model import FactProfile, FactScope
from computer_use.native.query.read_profile import read_fields

if TYPE_CHECKING:
    from collections.abc import Callable

    from computer_use.interaction.read.acquisition.facts.model import FactReadRequest, NativeReadCapabilities
    from computer_use.native.contracts import Binding
    from computer_use.pipeline.core import Control
    from computer_use.protocol.records import Record


def validate_fact_scope(target: Binding, max_nodes: int, max_depth: int | None) -> None:
    """Validate the requested native node against the admitted read scope.

    Args:
        target: Native identity within the current application and window scope.
        max_nodes: Maximum number of native objects this collection may read.
        max_depth: Maximum native relation depth; None uses the existing platform default.
    """
    if target.node is None:
        raise ComputerUseError(
            {
                "code": "observation_incomplete", "effect": "none", "target": "native observation",
                "detail": "Accessibility root unavailable in this observation.",
            }
        )
    if type(max_nodes) is not int or not 1 <= max_nodes <= 2000:
        raise ValueError("Invalid native read budget")
    if max_depth is not None and (type(max_depth) is not int or not 0 <= max_depth <= 2000):
        raise ValueError("Invalid native read budget")


def resolve_fact_scope(
    request: FactReadRequest,
    control: Control,
    *,
    validate: Callable[[Binding, int, int | None], None] = validate_fact_scope,
) -> FactScope:
    """Resolve the read binding and requested relation-page scope.

    Args:
        request: A bounded native graph read within an already admitted operation.
        validate: Bound dependency for validate; invoked only at its existing stage.
    """
    read, node = request.read, request.node
    if read.target.capture is not None or node is not None and read.target.node not in (None, node):
        raise ValueError("Node collection cannot change an existing node or image scope")
    target = replace(read.target, node=node if node is not None else read.target.node)
    validate(target, request.max_nodes, request.max_depth)
    return FactScope(request, target)


def plan_fact_profile(scope: FactScope, capabilities: NativeReadCapabilities) -> FactProfile:
    """Pure capability-based profile planning; never spends a read budget.

    Args:
        scope: The exact native scope resolved from a fact-read request.
    """
    request = scope.request
    max_nodes, max_depth = request.max_nodes, request.max_depth
    children_page, relation_page = request.children_page, request.relation_page
    platform, features = capabilities.platform, capabilities.features
    if max_depth is None:
        # A path through N distinct collected objects has at most N-1
        # edges. Native collectors are iterative and deduplicate identity;
        # the node/time budgets already bound deep layout hierarchies.
        max_depth = max_nodes - 1 if "nativeNodeDepthBudget" in features else 40
    elif max_depth > 40 and "nativeNodeDepthBudget" not in features:
        raise ValueError("This driver supports an explicit depth of at most 40")
    options: Record = {} if children_page is None else {"children_page": children_page}
    if relation_page is not None:
        options["relation_page"] = relation_page
    fields = read_fields(request, platform, features, options)
    return FactProfile(scope, fields, max_depth, options)
