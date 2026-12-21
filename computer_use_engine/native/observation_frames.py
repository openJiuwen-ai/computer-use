# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Reassemble negotiated whole-window replies before the regular native reader."""

import base64
import json

from computer_use.protocol.session import NATIVE_PROTOCOL_VERSION

_LIMIT = 16 << 20
_MAX_ID = (1 << 53) - 1


def _natural(value):
    return type(value) is int and 0 <= value <= _MAX_ID


def _apply_delta(patch, previous, limit, platform):
    if (
        not isinstance(patch, dict)
        or set(patch) != {"base", "copies", "kind", "literal", "size"}
        or patch["kind"] != platform + "ObservationDelta"
        or not _natural(patch["base"])
        or patch["base"] != previous[0]
        or not _natural(patch["size"])
        or patch["size"] > min(limit, _LIMIT)
        or not isinstance(patch["copies"], list)
        or len(patch["copies"]) > 8192
        or not isinstance(patch["literal"], str)
        or len(patch["literal"]) > 4 * ((patch["size"] + 2) // 3)
    ):
        raise ValueError("protocol: invalid native observation delta")
    source = memoryview(previous[1])
    literal = memoryview(base64.b64decode(patch["literal"], validate=True))
    size = patch["size"]
    parts = []
    cursor = copied = 0
    for item in patch["copies"]:
        if not isinstance(item, list) or len(item) != 3 or not all(map(_natural, item)):
            raise ValueError("protocol: invalid native observation span")
        take, start, length = item
        end = cursor + take
        copied += length
        if length == 0 or end > len(literal) or start + length > len(source) or copied + len(literal) > size:
            raise ValueError("protocol: invalid native observation span bounds")
        parts.extend((literal[cursor:end], source[start : start + length]))
        cursor = end
    if copied + len(literal) != size:
        raise ValueError("protocol: inconsistent native observation size")
    parts.append(literal[cursor:])
    return b"".join(parts)


class ObservationFrames:
    """One acknowledged raw frame per connection, independent of the rendered view."""

    def __init__(self):
        self._target = None
        self._last = None

    def decoder(self, platform, target, query, decode):
        # Pin the requested base for this one reply. An eviction on the driver
        # just produces an ordinary observation with a new request id.
        previous = self._last if self._target == (platform, target) else None
        query["observationBase"] = previous[0] if previous else 0

        def receive(body, limit):
            outer = None
            # Only the compact delta envelope has this prefix. Full
            # observations go straight into Rust without a Python JSON tree.
            if body.startswith(b'{"id":') and b',"result":{"base":' in body[:64]:
                outer = json.loads(body)
                if (
                    not previous
                    or set(outer) != {"id", "session", "version", "result"}
                    or not _natural(outer["id"])
                    or outer["session"] != target.session
                    or not _natural(outer["version"])
                    or outer["version"] != NATIVE_PROTOCOL_VERSION
                ):
                    raise ValueError("protocol: unexpected native observation delta")
                body = _apply_delta(outer["result"], previous, limit, platform)
            result = decode(body, limit)
            if outer and (
                not result
                or "result" not in result
                or any(result.get(key) != outer[key] for key in ("id", "session", "version"))
            ):
                raise ValueError("protocol: mismatched native observation envelope")
            if result and "result" in result and _natural(result.get("id")) and result.get("session") == target.session:
                self._target = (platform, target)
                self._last = (result["id"], body) if len(body) <= _LIMIT else None
            return result

        return receive
