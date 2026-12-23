# 路由输出合同与 Linux 点击命中修复

## 问题与最终行为

1. route_task 原先把任务、候选、先验分数和结果拼成自由文本。现在模型收到固定 key/value 的 JSON，journal 和 CLI 消费同一份结构化 route。路由正常返回与任务完成分别表达；排名估计进入诊断而不重复进入模型上下文。
2. Linux 原生命中查询到 page tab list 后，其子命中查询可能返回 NULL，而其唯一选中子页仍能继续查询到真实编辑器。原逻辑的命中链停在粗粒度祖先，错误拒绝正常点击。修复只在原目标确属该选中分支时继续原生命中查询，仍要求命中原始目标，并保留窗口和输入派发前复查。
3. 原有 geometry pending 会丢掉具体失败原因。现在已有 insufficientEvidence 点击 offer 携带有界 pointerFailure，区分缺失/无效几何、provider 查询错误和真实 hit_mismatch；不新增全局准入条件或查询重试。

## route_task 合同

固定顶层字段为 `task`、`routing_status`、`decision`、`selection`、`candidates`、`subtasks`、`next`、`outcome`、`reason`、`error`。

- `routing_status` 为 completed / disabled / error；completed 只表示路由返回正常。
- `selection` 为唯一选择记录 `{id, kind}` 或 null；候选为 `{id, kind, eligible, reasons}`。
- `next` 为 `{action, tool, subtask_index}`，不重复完整 task。
- `outcome` 为 `{success, dispatched, executions}`。success 的 true / false / null 分别表示已验证完成、已确认失败、未执行或未知。
- executions 保存真实 `{path_id, status, dispatched, verdict, latency_s, error, output}`，未知效果不得直接按未执行重放。异常丢失完整结果时 dispatched 为 null。
- subtasks 保存每个子任务的 index、task、decision、selection、candidates、subtasks、reason；计划存在不代表已全部执行。

SDK 路线的 `executions[i].dispatched` 指脚本是否已发往执行进程。已发送为 `true`，确认未发为 `false`，连接中断且缺少派发证据时为 `null`。是否向应用派发了业务输入要看脚本内的动作回执。子任务中有任一已发，`outcome.dispatched` 即为 `true`。其余情况下，存在未知或因异常丢失结果则为 `null`，明确全部未发或仅选路时为 `false`。

Python 的 `RouteExecution.dispatched` 类型为 `bool | None`。原先用 `not execution.dispatched` 判断未发送的调用者应改用 `execution.dispatched is False`。遇到 `None` 时先核实原目标状态与中断记录，避免重复派发。

`ToolOutput.data.content` 是 route 的紧凑 JSON 序列化，`data.route` 是同一结构化对象。journal 的 result 为 `{success, route, diagnostics, error}`，不再另存重复的 content；CLI debug 直接显示 route。`ToolOutput.success` 是路由工具返回状态，不能用于代替 `outcome.success`。

diagnostics 按候选 id 和子任务 index 保存 score/breakdown。这些数值来自先验与历史样本，用于候选排序和诊断。本次任务的实际结果由 outcome 表达。统计文件不可用时记录告警，单次结果和取消仍照常返回。加载历史时逐行处理，损坏的样本不会算作成功或失败。

**参考客户端如何核实 SDK 脚本。** 验证器读取这次 MCP 实际交付的全部文本块与对应回执。客户端给模型的建议和上次中断的恢复提示另行展示。先验收再节选，否则第 4,096 个字符可能被正则表达式当成正文结尾，末尾的凭证也可能丢失。这里的完整文本限于服务器实际交付的部分，不含仍待续取的内容。

脚本已派发输入、随后读取或清理失败时，早先回执继续有效。即使部分输出匹配验证条件，也保留未确认状态，先核对受影响的对象。明确未发送的当前脚本和恢复出的旧脚本单独记账。用户已停止操作时，不再自动跟读或执行后续任务。

交给模型的单次执行 `output` 最多 2,000 字符。超限时，节选会给出缩短提示及可用的末尾 8 条动作摘要，沿用原编号，保留清理未知的标记。输入已经派发但结果不确定时，先读原目标的当前状态。见[路由与实际 MCP 证据回归](../../tests/unit_tests/agent/test_route_mcp_evidence.py)。

验证器收到无效的正则表达式或超出解析能力的嵌套内容时，执行号和动作回执仍保留。此时校验结果未知。字段确实不匹配时，摘要说明字段和期望值，实际内容留在原证据中。验证失败不能据此认定输入未发生。

| 场景 | next.action | next.tool |
| --- | --- | --- |
| 任务验证成功 | done | null |
| 已知失败或派发前参数错误 | replan | route_task |
| 效果/验证未知或路由异常 | observe | computer_use |
| 未执行的 GUI fallback | continue | computer_use |
| 正常拒绝、用户已停止本次操作或恢复记录中有未处理的用户停止 | ask_user | null |
| 路由关闭 | configure_routing | null |

GUI fallback 示例：

```json
{
  "task": "Edit the first line and save.",
  "routing_status": "completed",
  "decision": "execute",
  "selection": {"id": "gui://fallback", "kind": "gui"},
  "candidates": [{"id": "gui://fallback", "kind": "gui", "eligible": true, "reasons": []}],
  "subtasks": [],
  "next": {"action": "continue", "tool": "computer_use", "subtask_index": null},
  "outcome": {"success": null, "dispatched": false, "executions": []},
  "reason": "GUI fallback selected; no GUI task has been dispatched",
  "error": null
}
```

这是有意的输出合同变更。消费旧自由文本或旧 journal.result.content 的调用方应改用上述字段；仓内 prompt、CLI、路由集成测试同时更新。

## Linux 命中机制与边界

`NativeElementPointer._selected_branch_hit()` 仅在粗粒度原生命中停在容器后参与。原目标的有界实时父链必须证明它属于唯一选中子页；观察到竞争兄弟区域时不得绕过。沿选中子页继续调用 provider 原生命中接口，再由既有逻辑确认是原目标。子页标签自身的无效几何不能否定其内容区域的有效原生命中。

provider 回调后重新确认选择状态；后续鼠标移动与派发前检查复用这条查询路线。选择变化、遮挡或不同真实接收者继续阻止对应点击路线。已精确命中的正常路径不依赖 Selection 接口。不按应用名特判，不用坐标包含或 focus 代替 click，不扩大输入权限。

原生 API 依据：[Component.get_accessible_at_point](https://gnome.pages.gitlab.gnome.org/at-spi2-core/libatspi/method.Component.get_accessible_at_point.html) 返回点处的子对象且可能为 NULL，不保证最深叶节点；Selection 提供继续查询的入口，不代表操作已成功。

## 验证

在 develop `56c0e3e` 上先只应用回归测试，6 个最小用例全部按预期失败：兜底输出不能解析为 JSON、四个几何/命中诊断用例丢失原因、选中页内容原生命中被错误拒绝。集成修复后，这些用例随完整相关测试通过。

- Agent/routing/CLI 与 Linux 点击几何、写入准备、可选输入候选：162 passed。Agent 集成使用本机固定回复模型端点，确认模型收到的 JSON 与 journal.route 一致。
- Linux 相邻输入合同、点击续执行及 App 子类接口：244 passed、2 skipped。覆盖错误选中页、竞争目标、无 Selection、回调期间变化、移动后变化与遮挡。两项跳过依赖未构建的可选 Rust 读取扩展。
- 合计 406 passed、2 skipped。Python 3.12 环境下确认 SDK、Agent、MCP 和 Linux adapter 均从修复工作树导入。
- `git diff --check` 通过。变更 Python 文件的 Ruff 诊断与 develop 基线相比无新增；15 条原有诊断保持不变。

可在安装项目测试依赖后，从仓根复现两组测试：

```sh
uv run pytest tests/unit_tests/agent tests/regression/background/test_linux_click_hit_geometry.py tests/regression/test_linux_write_preparation.py tests/regression/test_linux_optional_input_candidates.py
uv run pytest tests/regression/background/test_linux_click_continuation.py tests/regression/background/test_linux_intent_contracts.py tests/regression/test_compound_context_pointer.py tests/regression/test_click_member_admission.py tests/regression/background/test_background_interface_parity.py tests/regression/desktop/test_background_public_contract.py
```

## Linux 编辑器诊断

原修复版本已在带标签页的 Linux 文本编辑器中验证：修复前点击未派发；修复后回执记录一次 XTest 点击及清理完成。在后续输入操作前，只读探针确认了光标位置变化，随后编辑和保存成功。上述实机结果属于原修复版本；develop 整合版本的验证为前述自动化回归。

只读探针 [linux_editor_click_probe.py](../../tests/manual/linux_editor_click_probe.py) 通过窗口标题选择目标，记录原生命中路径、控件状态和点击候选。运行前在 Linux 桌面打开目标文档，确保匹配窗口内只有一个可见、可编辑的文本区域：

```sh
PYTHONPATH=os_adapter/linux/src uv run python tests/manual/linux_editor_click_probe.py --window-title example.txt --output /tmp/editor-click-evidence.json
```

探针不派发输入，也不改变焦点；窗口标题由调用者指定。
