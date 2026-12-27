# macOS 通用桌面 Agent 配对评测

[run_pairs.py](run_pairs.py) 每次从当前工作树调用一次通用 Agent。[compare.py](compare.py) 按任务和配对编号比较两个版本。快速对照每项跑 3 对，共 30 次，供初步判断。原有不退化验收要求每项至少 5 对。只验证统计和用例准备逻辑时，运行下面的离线单测即可。

## 离线单测

在新版仓库根目录使用装有测试依赖的 Python 环境。这些测试使用模拟窗口、临时文件和模拟 HTTP 响应，不会操作真实桌面或请求模型。

```zsh
.venv/bin/python -m pytest -q -o addopts='' \
  tests/unit_tests/test_live_compare.py tests/unit_tests/test_live_pairs.py \
  tests/unit_tests/test_live_desktop_cases.py tests/unit_tests/test_live_lab.py
```

## 实机范围

实机会调用模型并操作当前登录的 macOS 桌面，可能切换前台、移动鼠标、写入文件。请使用隔离测试环境、受信任的模型服务和测试账号，确保屏幕已解锁，测试期间不并行操作同一桌面。任务指令和观察结果可能包含窗口内容或截图。准备和验收时另建的 SDK 会话禁用全局输入，Agent 自身仍遵循模型与工具配置。

| 参数 | 初始状态 | 独立验收 |
|---|---|---|
| `cars` | [lab.py](lab.py) 启动全新 Use Case 车谱窗口 | 核对筛选条件、匹配数量、首位车型详情与回答中的车型和马力。 |
| `studio` | 启动全新 Use Case 海报窗口 | 核对设置、预览状态与回答中的海报标题。 |
| `meeting` | 腾讯会议已登录中文界面，未打开预订草稿 | 核对新表单中的主题、指定日期、北京时间 15:00–15:30、不重复、无邀请和不添加到日历。**停在提交前。** |
| `textedit` | TextEdit 打开本次独立的 `CUA-Config.ini` | 通过 OS-Omni 的文本评分器核对保存后的副本。 |
| `excel` | Microsoft Excel 打开本次独立的 `CUA-Inventory.xlsx` | 通过 OS-Omni 的表格评分器核对保存后的单元格和公式。原题使用 LibreOffice Calc，本项属于 Excel 改编案例。 |

**腾讯会议不会由评测脚本提交。** 任务指令禁止提交、邀请或分享，验收时要求表单仍打开。这些检查无法阻止模型误点，也无法证明过程中从未提交。请在能够阻止真实预约的测试环境中运行此项。条件不足时先跳过，报告中保留未验证状态。[meeting_form.py](meeting_form.py) 仅用于单独检查能否打开表单，不参与配对计分。

[desktop_cases.py](desktop_cases.py) 只复制 OS-Omni 的输入素材，不执行原始初始化中关闭应用、清理用户数据等操作。文件用例会核对测试窗口中的文件地址，会议用例会核对新窗口和测试主题。若脚本无法确认归属而留下文档、草稿或确认框，请先检查现场再继续，避免误关原有窗口。

## 准备两个版本

1. 准备两个独立的工作树。对照版 `stock` 需支持原通用桌面入口和本文使用的 Agent 接口，新版为 `unified`。在**两个工作树根目录**分别执行以下命令，或复用对应工作树已验证的可编辑安装。详见 [macOS 构建与授权](../../../docs/build-from-source/macos.md)。

   ```zsh
   uv sync --python 3.12 --extra agent --group test
   uv run --no-sync computer-use-build
   uv run --no-sync computer-use-permissions
   ```

2. 核实两版的辅助功能与屏幕录制权限。两版使用相同的[模型配置](../../../docs/deepagent.md)、环境变量、工具权限、任务预算和应用版本。记录各自的提交号、未提交差异、依赖和驱动版本。不要把 API 密钥写进脚本、版本记录或报告。
3. 文件用例需要受信任的 OS-Omni 检出，包含 `tasks/v1/macos/textedit_config_rewrite.yaml`、`libreoffice_calc_add_formulas.yaml`、相关素材和 `evaluators/macos`。记录这份检出的版本。首次运行演示会用 Xcode 命令行工具编译 WebKit 测试窗口。车谱在缓存缺失或摘要不匹配时会下载并校验 Vega 车辆数据。

## 执行配对

在新版仓库根目录打开 zsh，替换以下路径。两个版本共用新版的评测脚本和同一份结果目录。运行器检查 Agent、SDK 和 MCP 模块是否来自当前工作树。参数 `stock` 与 `unified` 只给记录打标签，工作树和解释器决定实际运行的代码。

```zsh
NEW="$PWD"
OLD="/absolute/path/to/stock/computer-use"
CONFIG="$HOME/.computer-use/agent/config.yaml"
export OS_OMNI_ROOT="/absolute/path/to/OS-Omni"
export CUA_MEETING_DATE="$(TZ=Asia/Shanghai date -v+2d +%Y-%m-%d)"
RESULTS="$(mktemp -d "$HOME/cua-pairs.XXXXXXXX")"
printf '结果目录 %s\n' "$RESULTS"

run_cua_trial() (
  local root="$NEW"
  if [[ "$3" == stock ]]; then
    root="$OLD"
  fi
  cd "$root" || exit 1
  .venv/bin/python "$NEW/tests/manual/live/run_pairs.py" "$1" "$2" "$3" "$RESULTS" \
    --config "$CONFIG" --timeout 150
)
```

一次只执行一侧。可以先用以下两条命令验证车谱的第 1 对。运行完整批次时，使用新目录或跳过已记录的两次执行。

```zsh
run_cua_trial cars 1 stock
run_cua_trial cars 1 unified
```

以下批次在空结果目录中执行。相邻两对交换先后顺序，避免总由同一版承担首次启动开销。未具备腾讯会议测试条件时，从任务列表移除 `meeting`。固定同一个未来日期，跨午夜续跑时沿用原值。

```zsh
(
  set -e
  for pair in 1 2 3; do
    for task in cars studio textedit excel meeting; do
      if (( pair % 2 )); then
        run_cua_trial "$task" "$pair" stock
        run_cua_trial "$task" "$pair" unified
      else
        run_cua_trial "$task" "$pair" unified
        run_cua_trial "$task" "$pair" stock
      fi
    done
  done
)
```

如果要缩短已经开始的串行批次，可在结果目录的 `.stop-after-pair` 文件中写入最后一个允许执行的配对编号。运行器会在准备每项任务前读取该文件。超出范围时以状态码 75 退出，配合上面的 `set -e` 停止批次，已开始的任务正常完成。

## 检查与汇总

```zsh
"$NEW/.venv/bin/python" "$NEW/tests/manual/live/compare.py" "$RESULTS/results.jsonl"
```

- 每次执行有独立的 `<任务>-<编号>-<版本>` 目录。先写 `attempt.json`，独立核验后写 `result.json` 并追加 `results.jsonl`。演示另存 `checks.json`。保留失败、超时和核验异常记录。结果目录可能包含应用资料、工作文件和日志，分享前检查敏感信息。
- 退出码为零仍可能有 `ok=false`。清理失败也可能发生在结果已经写入之后。异常退出先比对目录、汇总记录和真实状态。仅补跑确认未执行的一侧，沿用原配对编号。目录已存在时运行器会拒绝覆盖。缺少完整回执时保留现场，避免盲目重放。
- 每项输出一行 JSON。全部已记录尝试都计入成功率。耗时从创建 Agent 前开始，到返回最终答复为止，包括 Agent 内部核验和重试，环境准备和外部评分另计。只对双方都成功的同条件配对计算中位数、范围和 `speedup`（原版中位数除以新版中位数）。
- 同一任务和编号下，两版的模型名或指令摘要不一致会列入 `mismatched`，缺一侧列入 `unmatched`，重复记录会报错。少于 5 对、存在不完整或不匹配的配对、共同成功少于 3 对时标为 `insufficient`。证据充分时，新版成功数不减少且中位耗时不增加即为 `pass`，否则为 `regression`。逐项判断，不用其他任务的提速抵消退化。
- `arms` 下的 `all`、`failed`、`common` 分别统计全部尝试、失败尝试和共同成功样本。模型调用统计覆盖 HTTPX 异步访问的 `/chat/completions` 请求，包含重试。某次用量缺失则该组对应 Token 总量为 `null`。其他传输路径需要额外核对，捕获到零次请求不能说明模型没有调用。
- 首次动作延迟取第一条含已派发或已验证回执的工具调用开始时间。它不表示首次画面生效时间。`recoveries` 统计恢复事件，`tool_errors` 统计工具报错。错目标、误拒绝、重复操作和越权仍需结合实际执行证据单独检查。

## 普通模式与 DeepAgent 流式短命令对照

两组都输出短命令。实验脚本直接选择被测实现，不依赖面板环境变量。结果写到工作树之外的新路径。先核对模型目录中的模型 ID 以及配置的默认模型，两项实验应使用同一个实际模型。

```sh
RESULTS="$(mktemp -d "$HOME/cua-short-deep.XXXXXXXX")"
.venv/bin/python tests/manual/live/short_deep_ab.py "$RESULTS/state.jsonl" --model qwen4
export COMPUTER_USE_MACOS_DRIVER=parent
.venv/bin/python tests/manual/live/short_commands_ab.py "$RESULTS/check" --deep --preflight
.venv/bin/python tests/manual/live/short_commands_ab.py "$RESULTS/cold" --deep --config "$HOME/.computer-use/agent/config.yaml"
.venv/bin/python tests/manual/live/short_commands_ab.py "$RESULTS/warm" --deep --warm --config "$HOME/.computer-use/agent/config.yaml"
```

- `short_deep_ab.py` 中 A 为 OrdinaryAgent，B 为 DeepAgent。真实模型分别操作同一初始状态的模拟应用。评分检查保存内容、写入次数、设置状态和实际送入模型的证据。两组再用同一条录制输出做无网络等待回放，核对所有 `same_*` 字段。回放的 token 来自原始响应，不会产生新请求。
- `short_commands_ab.py --deep` 沿用原实验的 C 表示 OrdinaryAgent，D 表示 DeepAgent。独立进程从同一配置加载默认模型，每次启动全新的 Use Case 窗口，禁用全局输入。原生窗口身份、最终控件树及答案均须通过核验。只在已配置开发驱动且宿主获授权时使用上面的 `parent` 设置。
- 普通计时从模型配置完成后开始，包含首次加载 Agent 模块。加 `--warm` 后预先加载两种模块，另记 `excluded_import_seconds`，不预热模型。核对 `sdk_starts_before_last_delta` 和 `dispatches_before_last_delta` 可区分 SDK 已开始操作和驱动已回执。窗口启动或验收失败时保留原始记录，单独标记补测。单次配对只能用于排查明显退化。
