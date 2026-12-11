# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""`model_timeout` must reach the client, not be silently dropped."""

from computer_use_agent.cli.config import client_settings


def test_model_timeout_sets_stream_budgets():
    got = client_settings({"model_timeout": 600}, {"client_provider": "OpenAI"})
    assert got["timeout"] == 600.0
    assert got["stream_idle_timeout"] == 600.0
    # 300s is the library default. The cap used to be 120s, and five scored
    # runs died at exactly 120.0s with chunk_count=0 before the same task
    # passed on the next attempt, so the cap now leaves the provider room while
    # still expiring a dead endpoint inside the whole-call budget.
    assert got["stream_first_chunk_timeout"] == 300.0


def test_explicit_client_settings_win():
    got = client_settings(
        {"model_timeout": 600},
        {"stream_idle_timeout": 45.0, "timeout": 90.0},
    )
    assert got["stream_idle_timeout"] == 45.0
    assert got["timeout"] == 90.0
    assert got["stream_first_chunk_timeout"] == 300.0


def test_first_chunk_cap_is_configurable_and_bounded_by_model_timeout():
    assert client_settings(
        {"model_timeout": 600, "stream_first_chunk_timeout": 420}, {}
    )["stream_first_chunk_timeout"] == 420.0
    # An explicit client setting wins over both the top-level key and the default.
    assert client_settings(
        {"model_timeout": 600}, {"stream_first_chunk_timeout": 90.0}
    )["stream_first_chunk_timeout"] == 90.0
    # It can never outlast the whole-call budget.
    assert client_settings({"model_timeout": 180}, {})["stream_first_chunk_timeout"] == 180.0


def test_absent_timeout_leaves_sdk_defaults():
    got = client_settings({}, {"client_provider": "OpenAI"})
    assert "stream_idle_timeout" not in got
    assert "timeout" not in got


def test_retries_are_opt_in():
    assert client_settings({"model_max_retries": 3}, {})["max_retries"] == 3
    assert "max_retries" not in client_settings({}, {})
