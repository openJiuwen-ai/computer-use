# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""QUERY/RESOURCE: collect_applications using only the named query service."""


def collect_applications(ctx, directory, window_summary=False):
    return directory.applications(ctx, window_summary=window_summary)


CONTRACT = {
    "input": ("ctx", "directory", "window_summary"),
    "output": "native result or original validation result",
    "effects": ("QUERY", "RESOURCE"),
    "borrows": ("ctx", "directory"),
    "writes": ("original registry during collection",),
    "failure_boundary": "original failure propagation; no retry or input",
}
