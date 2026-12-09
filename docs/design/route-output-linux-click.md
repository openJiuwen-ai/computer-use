# 路由输出合同与 Linux 点击命中修复

## 范围与基线

本次将已验证的 route_task 输出和 Linux 点击修复整合到最新 develop `56c0e3ea596f34a57b9fac4e58e62c9d7e16ed09`。整合、提交及创建 PR 已由本次用户请求授权；仅包含产品代码、对应回归、可复现的只读探针和设计验证说明。既有实验记录和真实运行成绩继续保留，不包含实验机器配置、凭据、录像或任务改写。

上午讨论的观察压缩在原 develop 基线中已经存在：紧凑操作说明、被动 caret 过滤和按实际交付计算的观察差分。本次复用这些实现，通过输出交付和完整任务轨迹验证效果，不再引入重复的压缩机制。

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

`ToolOutput.data.content` 是 route 的紧凑 JSON 序列化，`data.route` 是同一结构化对象。journal 的 result 为 `{success, route, diagnostics, error}`，不再另存重复的 content；CLI debug 直接显示 route。`ToolOutput.success` 是路由工具返回状态，不能用于代替 `outcome.success`。

diagnostics 按候选 id 和子任务 index 保存 score/breakdown。这些数值来自先验与历史样本，不是本次任务的置信度、模型计费或 benchmark 得分。排名、执行器、验证器和权限算法不变；旧 `render_plan` 文本协议删除，不保留双轨输出。

| 场景 | next.action | next.tool |
| --- | --- | --- |
| 任务验证成功 | done | null |
| 已知失败或派发前参数错误 | replan | route_task |
| 效果/验证未知或路由异常 | observe | computer_use |
| 未执行的 GUI fallback | continue | computer_use |
| 正常拒绝 | ask_user | null |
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

## 验证计划

- 将最小新增回归先应用于最新 develop：验证旧非 JSON 输出、geometry 诊断丢失及选中分支点击误拒绝可复现；再集成修复确认通过。
- 运行 Agent/routing/CLI 相关测试，包含本机固定回复模型端点的实际工具消息验收：模型 JSON 与 journal.route 一致，不调用付费模型。
- 运行 Linux 点击几何、写入准备、可选输入候选及相邻输入合同回归；覆盖错误选中页、竞争目标、无 Selection、回调期间变化、移动后变化与遮挡。
- 核对最新 develop 的 App 子类相关回归、所用 Python 模块实际来自本工作树，完成 Ruff 与 diff 检查。
- 保留原完整 flash01 与后续 flash02/03 的真实验证边界：旧源码验证不冒充本次新基线完整模型重跑，单题结果不扩展为全量成功率。

## 已有真实运行证据

原修复版本的 Linux 实测中，旧点击没有派发且 caret 保持 0；修复后公共回执记录一次 XTest 点击、清理完成，后续任何 focus/key/text 之前的独立只读探针看到 caret 为 88。完整编辑/保存评分通过。只读复现探针见 `tests/manual/linux_flash01_click_probe.py`。

完整 flash01 Agent 验证中，输入 token 从 123,799 降为 97,371，轮数 7→8，工具错误 1→0，文件评分通过。观察压缩主体来自既有 develop；单次模型决策顺序不同，不能把差异都归因于本补丁。flash02 后续成功验证相同点击链；flash03 仍暴露非活动标签页 scrollIntoView 准备失败，本修复没有宣称覆盖该问题。

## 最新基线整合验证

在 develop `56c0e3e` 上先只应用回归测试，6 个最小用例全部按预期失败：兜底输出不能解析为 JSON、四个几何/命中诊断用例丢失原因、选中页内容原生命中被错误拒绝。集成修复后，这些用例随完整相关测试通过。

- Agent 全套与 Linux 点击几何、写入准备、可选输入候选：162 passed。
- Linux 点击续执行、意图合同、组合指针、点击准入及最新 App 子类接口相关测试：244 passed、2 skipped。两项跳过依赖当前工作树未构建的 Rust 读取扩展；不计入通过数。
- 合计 406 passed、2 skipped。Agent 集成测试使用固定回复的本机模型端点，验证实际交付消息，不消耗真实模型 API。
- 复用已有 Python 3.12 测试环境，但通过独立模块路径将 SDK、Agent、MCP 和 Linux adapter 全部绑定到本次工作树；验证了导入位置，避免测到旧实验源码。
- `git diff --check` 通过。对所有变更 Python 文件运行 Ruff 并逐项与同文件的 develop 基线比较：15 条现存诊断保持不变，新增诊断为 0；新合同回归和只读探针无诊断。未混入无关格式清理。
- 只读代码复审确认仓内 prompt、CLI、模型交付及 journal 消费路径同步；设计文档链接已修正。未在新基线上重新调用付费模型或执行远端桌面任务，上节真实运行证据仍属于原修复版本。

可在安装项目测试依赖后，从仓根复现两组测试：

```sh
uv run pytest tests/unit_tests/agent tests/regression/background/test_linux_click_hit_geometry.py tests/regression/test_linux_write_preparation.py tests/regression/test_linux_optional_input_candidates.py
uv run pytest tests/regression/background/test_linux_click_continuation.py tests/regression/background/test_linux_intent_contracts.py tests/regression/test_compound_context_pointer.py tests/regression/test_click_member_admission.py tests/regression/background/test_background_interface_parity.py tests/regression/desktop/test_background_public_contract.py
```
