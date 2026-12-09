# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Derive selectors from a bound node and round-trip them through the caller's lookup scope."""

from dataclasses import replace

from computer_use.errors import ComputerUseError
from computer_use.native.query.path import TargetQuery
from computer_use.native.scopes import window_binding
from computer_use.protocol.element_path import MAX_PATH_SEGMENTS, valid_path_text


class _IdentityQuery(TargetQuery):
    """Read the same native role, accessible name and identifier consumed by TargetQuery."""

    async def segments(self, token):
        role = await self._match_value(token, "role")
        base = {"role": role} if valid_path_text(role) and role != "unknown" else {}
        identifier = await self._match_value(token, "identifier")
        try:
            name = await self._match_value(token, "name")
        except ComputerUseError as error:
            if error.code != "observation_incomplete":
                raise error  # noqa: TRY201 - CodeCheck G.ERR.06 requires the original exception instance.
            name = None
        value_named_roles = {"comboBox", "textArea", "textField", "edit", "staticText"}
        if role in value_named_roles and name == await self._field(token, "value"):
            name = None
        fields = {k: v for k, v in (("identifier", identifier), ("name", name)) if valid_path_text(v)}
        segments = [{**base, k: v} for k, v in fields.items()]
        if len(fields) == 2:
            segments.append({**base, **fields})
        if base and not segments:
            segments.append(base)
        return role, segments

    async def parent(self, token):
        parents = await self._relation(token, "parent", read_missing=True, optional=True)
        return parents[0] if len(parents) == 1 else None


async def export_element_path(port, binding, lookup):
    """Return a serializable path that resolves to the original binding, including its window."""

    async def read_node(node, operation):
        async with port.calls.open(window_binding(binding), 30000) as read:
            query = _IdentityQuery(port, read.token, replace(binding, node=node), read.remaining, max_depth=0)
            return await operation(query, node)

    incomplete = None
    failure_code = "element_not_found"

    async def match(prefix, segments, node):
        nonlocal incomplete, failure_code
        if len(prefix) >= MAX_PATH_SEGMENTS:
            return None
        expected = replace(binding, node=node)
        for segment in segments:
            path = [*prefix, segment]
            try:
                selected = await lookup(path)
            except ComputerUseError as error:
                if error.code == "observation_incomplete":
                    incomplete = error
                elif error.code == "ambiguous_target":
                    failure_code = error.code
                elif error.code != "element_not_found":
                    raise error  # noqa: TRY201 - preserve the original structured failure (G.ERR.06).
            else:
                if selected == expected:
                    return path
        return None

    node = binding.node
    descendants = {}
    leaf_segments = ()
    while node is not None and node not in descendants:
        role, segments = await read_node(node, _IdentityQuery.segments)
        if descendants and role in {"application", "window", "sheet"}:
            break
        path = await match([], segments, node)
        if node == binding.node:
            if path is not None:
                return path
            leaf_segments = segments
        elif path is not None:
            # Try the leaf directly from each proven anchor. The normal matcher
            # already crosses transparent wrappers, so they can be omitted.
            resolved = await match(path, leaf_segments, binding.node)
            for child, choices in reversed(descendants.items()):
                if resolved is not None or child == binding.node:
                    break
                anchor = await match(path, choices, child)
                if anchor is not None:
                    path = anchor
                    resolved = await match(path, leaf_segments, binding.node)
            if resolved is not None:
                return resolved
        descendants[node] = segments
        node = await read_node(node, _IdentityQuery.parent)

    if incomplete is not None:
        raise incomplete
    raise ComputerUseError(
        {
            "code": failure_code,
            "effect": "none",
            "target": "element path",
            "detail": "No unique reusable path to this element in the lookup scope.",
        }
    )
