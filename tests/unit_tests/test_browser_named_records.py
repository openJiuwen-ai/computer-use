# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Named query validation agrees across MCP and the SDK."""

import pytest
from jsonschema import Draft202012Validator

from computer_use.protocol.record_query import QUERY_SCHEMA, valid_query


@pytest.mark.parametrize(("query", "ok"), [
    ({"filter": {"数量": {">=": 3}}, "min": "成本", "return": ["商品"], "count": True}, True),
    ({"min": "price", "return": ["title", "price"]}, True),
    ({"filter": {"City": {"contains": "West"}}}, True),
    ({"where": [{"field": 0, "op": "gt", "value": 3}]}, True),
    ({"filter": {"Price": {">": "5"}}}, False),
    ({"filter": {"Price": {"exec": 0}}}, False),
    ({"filter": {str(i): {"=": 1} for i in range(9)}}, False),
    ({"count": 1}, False),
    ({"return": ["Price", "Price"]}, False),
    ({"min": "Cost", "max": "Cost"}, False),
    ({"min": "Price", "where": []}, False),
])
def test_query_formats(query, ok):
    assert valid_query(query) == ok
    assert Draft202012Validator(QUERY_SCHEMA).is_valid(query) == ok
