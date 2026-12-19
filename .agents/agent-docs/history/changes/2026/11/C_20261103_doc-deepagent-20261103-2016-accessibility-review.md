---
topics: ["agent-integration", "build-runtime"]
relations:
  related: ["I_20261103_cua-0008-keyboard-ax-editable-gate", "I_20261103_cua-0009-observation-cleared-by-later-error", "I_20261103_cua-0010-postwrite-budget-drops-observation", "I_20261103_cua-0011-unknown-rendered-empty", "I_20261103_cua-0012-settings-target-click-no-effect", "I_20261103_cua-0013-window-transition-roundtrips", "I_20261103_cua-0014-print-auto-observation-duplication"]
sources: ["cua-docs:deepagent-20261103-2016-accessibility-review.zh-CN.md"]
---

# DeepAgent 20:16 辅助功能权限任务复盘

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

日期：2026-11-03，Asia/Shanghai。用户要求检查最近一次执行；本轮只读取历史记录、截图和相关源码，没有重放桌面操作、执行测试或修改产品代码。用户已确认：看到卡住后主动中断。

最近运行是 20261103T121450Z-da9b195b，模型 deepseek-flash。启动于 20:14:53；用户 20:16:16 发出任务：“设置-权限管理的辅助功能，点加号，搜一下 jiuwenswarm。中间如果需要用户通过的话我会通过的”。最后工具结果为 20:17:55，随后 MCP 连接关闭。

## 机制与选择

第 13 次不是“没有做写后观察”：日志第 51876 行已出现终端的 observation_captured，最后的 observation 日志还保留 14,055 字符完整采集结果。但实际 MCP CallToolResult 只有点击回执和输入错误，没有任何终端观察正文。

原因是 WriteFailureBoundary遇到任何异常就调用 pending_observations_discarded(self.controller)；MCP 按整个 source 删除待交付观察。后句 type_text 为 effect=none，仍把前句 click 后的有效观察一起删掉。

## 验证及边界

第 9 次点击公开元素 625（“应用程序”搜索范围），原目标命中确认且定向路线 ready。实际发送 CGEvent.postToPid 的 enter/move/down/up；回执如实为 dispatched、application effect unconfirmed。

后续三份原生查询均显示：

原件 `cua-docs:deepagent-20261103-2016-accessibility-review.zh-CN.md`。 内容摘要 `73ea4b357dc0b20d`。

[相关 · 终端键盘接收能力被等同于 AX 属性可编辑](../../../issues/2026/11/I_20261103_cua-0008-keyboard-ax-editable-gate.md) · [相关 · 后句未派发的失败清除前句已捕获的观察](../../../issues/2026/11/I_20261103_cua-0009-observation-cleared-by-later-error.md) · [相关 · 预算触顶作废首次写后采集](../../../issues/2026/11/I_20261103_cua-0010-postwrite-budget-drops-observation.md) · [同月目录](INDEX.md)
