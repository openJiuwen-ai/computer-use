# 构建、诊断与验证

有具体故障时先用[定位手册](../troubleshooting/INDEX.md)选最小对照，按[模块](../modules/INDEX.md)核对源码与测试。复用[历史实测](../../history/CASES.md)时记录本次实际加载的包和驱动。

| 目标 | 从仓库根目录开始 |
| --- | --- |
| 源码开发 | 运行 `uv sync`，再执行 `uv run --no-dev computer-use-build` 准备本机驱动。平台工具链和从源码打包的要求见[构建指南](../../../../docs/build-from-source.md)。 |
| 运行参考 Agent 或 MCP | `uv sync --extra agent` 安装参考客户端依赖。用 `uv run computer-use-agent --help` 查看本分支 CLI，配置模型后运行 `uv run computer-use-agent`。MCP 服务入口为 `uv run computer-use-mcp`。[脚本定义](../../../../pyproject.toml) · [参考客户端说明](../../../../docs/deepagent.md) · [MCP 接入](../../../../docs/mcp.md) |
| 核对程序来源 | 从实际宿主核对 Python 模块位置、驱动可执行文件、构建提交及必要的二进制摘要。安装包、开发驱动和旧缓存可能并存。[版本与来源](../../../../computer_use_engine/runtime_provenance.py) · [平台准备](../../../../scripts/native.py) |
| 从执行记录定位 | 取最早出现偏差的一次观察或原子操作。对齐目标引用、窗口、原始输入、已派发的阶段、独立收件和写后观察。保留动作之前的初态，区分模型调用、SDK、系统提供者及宿主的问题。[诊断](../../../../computer_use_engine/diagnostics.py) · [历史来源与批次](../../history/COVERAGE.md) |
| 跑最小或核心 UT | `uv run pytest tests/unit_tests/<文件>.py -k <用例>` 只执行相关用例。`uv run pytest tests/unit_tests` 执行核心集合。结构调整还应执行[组合检查](../../../../tests/unit_tests/test_interaction_composition.py)。 |
| 跑全量与平台验收 | `uv run pytest tests` 按分支配置收集完整 Python 测试。原生套件及 `tests/manual/` 中的脚本有独立前提；按脚本入口准备真实桌面、应用、权限及测试数据。[原生套件](../../../../tests/native/) · [实机脚本](../../../../tests/manual/) |
| 提交前检验 | `uv run ruff check .` 检查 Python，格式按项目 Ruff 配置、行宽 120。核对旧行为复现、候选的最小回归、相邻正常行为与原任务链。记录实际执行的测试、平台与未覆盖条件。[项目配置](../../../../pyproject.toml) |
| 维护手册和档案 | 当前约定更新到所属模块或契约。可复用的对照补到故障定位页，带日期的证据从[编目与索引维护](history.md)进入。 |

[返回项目手册](../INDEX.md)
