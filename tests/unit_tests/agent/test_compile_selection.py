# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from computer_use_agent.compile.compiler import Compiler


def test_search_uses_entire_library_and_pins_relevant_subtask(tmp_path):
    compiler = Compiler(tmp_path, None, lambda *_: None)
    formats = {
        "method": "format_number_range",
        "title": "设置数字格式",
        "intent": "设置工作表区域的小数位数",
        "parameters": {},
        "package": "calc",
    }
    records = [
        (
            f"other.refresh_{i}",
            {
                "version": str(i),
                "catalog": {
                    "method": f"refresh_{i}",
                    "title": "刷新列表",
                    "intent": "刷新列表",
                    "parameters": {},
                },
            },
        )
        for i in range(15)
    ]
    records.append(("calc.format_number_range", {"version": "43", "catalog": formats}))
    compiler.library.catalog_records = lambda: records
    offered = compiler.catalog(query="先把工作表区域设置为两位小数，再检查异常行")
    assert [(item["program_id"], item["version"]) for item in offered] == [("calc.format_number_range", "43")]
    assert compiler.catalog(query="截一张屏幕截图") is None


def test_contradictory_input_receipt_cannot_finish_a_task(tmp_path):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from computer_use_agent.compile import calc

    compiler = Compiler(tmp_path, None, lambda *_: None)
    args = {"document": "/tmp/example.xlsx", "sheet": "Test", "range": "A1", "decimals": 2}
    artifact = compiler.library.draft("example", args)
    scope, expected = artifact.expectation(args)
    reply = {
        "definition": artifact.definition,
        "parameters": args,
        "status": "succeeded",
        "effect": "none",
        "execution_id": "one",
        "detail": "Already formatted",
        "acceptance": {
            "value": "TRUE",
            "scope": scope,
            "condition": calc.ACCEPTANCE,
            "evidence": {"execution_id": "one", "expected_sha256": expected},
        },
    }
    compiler._run_code = AsyncMock(
        return_value=SimpleNamespace(
            success=True,
            data={
                "execution_progress": {"completion": "finished", "receipts": [{"status": "dispatched"}]},
                "mcp_result": {"structuredContent": reply},
            },
        )
    )
    result = asyncio.run(compiler._execute(artifact, args, "Format"))
    assert (result["status"], result["effect"], result["fallback_allowed"]) == ("unconfirmed", "unknown", False)
    assert result["mcp_progress"]["receipts"]


def test_discussed_revision_is_available_on_a_short_followup(tmp_path):
    compiler = Compiler(tmp_path, None, lambda *_: None)
    metadata = {"method": "calculate", "title": "计算器", "intent": "执行整数加法", "parameters": {}}
    compiler.library.catalog_records = lambda: [("calculator.calculate", {"version": "a1", "catalog": metadata})]
    # The message alone contains no application or method name.
    assert compiler.catalog(query="就用它吧", preferred="calculator.calculate")[0]["version"] == "a1"
    assert compiler.catalog(query="就用它吧", preferred=None) is None
