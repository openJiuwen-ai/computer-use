# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from computer_use_native_tools.evaluation.compile_usage import model_usage, usage_counters


def test_usage_records_uncached_tokens_and_preserves_provider_zero():
    deepseek = usage_counters(
        {
            "input_tokens": 120,
            "output_tokens": 9,
            "cache_read_tokens": 0,
            "cache_miss_tokens": 120,
            "cache_authoritative": True,
        }
    )
    openai = usage_counters(
        {
            "prompt_tokens": 100,
            "completion_tokens": 6,
            "prompt_tokens_details": {"cached_tokens": 80},
        }
    )
    total = model_usage([{"tokens": deepseek}, {"tokens": openai}])
    assert total == {"model_calls": 2, "input": 220, "output": 15, "total": 235, "cache_hit": 80, "uncached_input": 140}


def test_ambiguous_cache_and_partial_receipts_remain_unknown():
    ambiguous = usage_counters(
        {
            "input_tokens": 100,
            "output_tokens": 10,
            "cache_read_tokens": 15,
            "cache_authoritative": False,
        }
    )
    assert ambiguous["cache_hit"] is None and ambiguous["uncached_input"] is None
    absent = usage_counters(None)
    assert all(value is None for value in absent.values())
    assert model_usage([{"tokens": ambiguous}, {"tokens": absent}])["total"] is None
