# 回归测试

`tests/regression/` 包含原生协议回放、读写行为矩阵、MCP 和 Agent 交付、平台模拟与打包测试。测试代码、夹具和 SDK 一起维护。适用于同一个契约的快速 UT 仍放在 `tests/unit_tests/`。

## 流水线单元测试

从仓库根目录执行以下命令，安装依赖和运行单测一步完成。可在命令末尾追加 `-k`、`--cov` 等 pytest 参数。

```sh
uv run --no-project tests/run_unit_tests.py
```

入口在临时环境中安装可编辑的 SDK 和 `test`、`build` 依赖组，报告写入 `outputs/unit_test_report.html`。省略 `--no-project` 或提前执行 `uv sync` 都会让 uv 检查项目锁文件。首次生成锁文件时，uv 会解析所有可选依赖，包括 Agent 间接引入的 `caio`。

## 包含 Agent 的单测与回归测试

上面的单测环境会按 `tests/unit_tests/agent/conftest.py` 跳过依赖 openJiuwen 的用例。需要覆盖 Agent 时，使用 Python 3.11–3.13，按以下方式准备环境并选择测试范围。直接运行 `pytest` 只收集单测，回归测试需要显式指定目录。

```sh
uv sync --no-default-groups --group test --group build --extra agent
uv run --no-sync pytest tests/unit_tests
uv run --no-sync pytest tests/regression --html=outputs/regression_report.html
uv run --no-sync pytest tests/unit_tests tests/regression --html=outputs/regression_report.html
```

完整回归需要同一源码、主机平台和 Python ABI 的 Rust 读扩展。先按[源码构建指南](../../docs/build-from-source.md)准备 Rust 工具链，再从当前检出生成扩展。如果需要跑本机驱动握手测试，也构建当前检出的驱动。

```sh
uv run --no-sync python -c "from pathlib import Path; from scripts.read_engine_build import build_read_engine, host_build; root = Path.cwd(); build_read_engine(root, root / 'computer_use_engine/interaction/read/accessibility' / host_build().filename)"
uv run --no-sync computer-use-build
```

全量报告需记录跳过的用例。Windows 文件系统、GDI+ 和公共数据目录用例需要 Windows。真实桌面验收及原生测试继续使用各自的平台入口。
