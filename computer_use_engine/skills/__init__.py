# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Packaged instructions for SDK clients and Skill-capable hosts."""

from importlib.resources import files


def compile_skill_directory():
    return files(__package__).joinpath("compile-app")
