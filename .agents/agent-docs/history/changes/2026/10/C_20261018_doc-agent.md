---
topics: ["agent-integration"]
relations:
  related: ["I_20261018_cua-0015"]
sources: ["cua_issues:windows/issues/CUA-0015/evidence/20261018-2354-paragraph-candidate/C8-rejected-candidate/docs/api/agent.md"]
---

# Agent API（v4-py）

研发或验收记录。日期 2026-10-18 采用来源文件或批次日期。

本文对应 computer-use-v4-py 分支的 v4-py Python API；设计版本沿用 v4，包版本为 0.0.1。当前契约以 SDK 导出类型、Skill 与本文的行为约定为准。实际支持范围及待解决问题见当前状态。state.text 是有界 full；MCP 可自动呈现 diff，read({"full": True}) 强制全量呈现。

Computer → App → Element。Computer 表示当前电脑，App 表示一个固定的工作窗口及其交互范围（类比屏幕共享时选择的窗口），Element 表示本次观察中的一个原生无障碍元素。窗口和控件层级通过文本表达，不增加 Window 类或定位语言。

## 机制与选择

通过 computer_use({"code": "Python 代码", "title": "操作说明"}) 执行，另用独立工具 computer_use_reset({}) 清空 Python 环境并停止本会话的窗口捕获。重置保留应用、文件、已发生的操作和 MCP 连接；下次执行重新创建句柄并读取。详见接入与生命周期。title 是一句操作说明（去除首尾空白后 1–200 字符），供宿主显示并记录到日志；描述操作意图，不提前宣称成功。不传时兼容原有调用。标题不进入 Python 环境或原生后端协议，不改变工具返回的观察。环境提供 computer、print(*values)、printImage(png)。

返回内容的当前展示约定见工具返回展示：窗口观察带来源标识；内容选区和菜单选区分开；动作回执保留逐次目标与状态，对相同详情作本次调用内的引用；已自动显示的同一个 ActionResult 不因再次直接 print 而重复。截图可用与图片已交给模型分开描述。这些变化不修改原生操作协议、元素绑定、输入准备或坐标校验。

## 验证及边界

SDK 抛出带字段的 ComputerUseError：code、effect、target、detail、next。普通调用仍只需 await/catch，不需要增加模型工具或预检步骤。分类在失败源头产生，不根据错误文案、控件名称或系统语言猜测。

协议中的 detail 只描述原因和阶段事实；影响 effect 与恢复建议 next 分开传递，由 SDK 统一生成一份 Effect 和 Next 展示。多层错误保留原始原因，部分输入不能被后续校验降为未执行；应用文字中出现相同字样也不会覆盖这些字段。

原件 `cua_issues:windows/issues/CUA-0015/evidence/20261018-2354-paragraph-candidate/C8-rejected-candidate/docs/api/agent.md`。 内容摘要 `88c226bc739885c7`。

[相关 · \[Windows\] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行](../../../issues/2026/10/I_20261018_cua-0015.md) · [同月目录](INDEX.md)
