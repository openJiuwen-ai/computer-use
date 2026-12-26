#!/bin/zsh
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
set -eu
cd -- "${0:A:h}"
# Finder may omit Homebrew from PATH when starting the first Electron build.
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
if [[ ! -x .venv/bin/python ]]; then
    printf '%s\n' '未找到项目 Python 环境，请先在本仓库运行 uv sync --python 3.12 --extra agent。' >&2
    exit 1
fi
exec .venv/bin/python -m computer_use_agent.cli.live "$@"
