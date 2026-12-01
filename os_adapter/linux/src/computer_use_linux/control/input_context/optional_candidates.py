# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local query failures do not invalidate independent object contracts."""

from computer_use_linux.contracts.protocol import Failure


def local_query_failure(error, request_effect):
    if request_effect != "none":
        return False
    return not isinstance(error, Failure) or (
        error.effect == "none" and error.code in (
            "input_unavailable", "unsupported_operation", "observation_incomplete", "ambiguous_target",
        )
    )


def can_keep_object_contracts(result, error, request_effect, unit):
    return local_query_failure(error, request_effect) and any(
        primitive["unit"] == unit and primitive["channel"] == "object" and primitive["supported"] == "yes"
        for primitive in result["primitives"]
    )
