---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/resizing-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 内容尺寸变化时的输入验收

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

Sonoma 的真实 Finder 重命名任务中，编辑器是一个独立顶层界面，宽度随文字变化。键盘发送前和完成后的校验复用了截图坐标的几何校验，正常缩放被当作窗口过期，出现只输入部分文件名的错误。模型通过多次恢复完成任务，但这不能当作输入接口已经可靠。

## 机制与选择

现在将两类证据分开：

## 验证及边界

环境：macOS 14.8.3、Apple Silicon、Swift 6.0.2、Node 22.18.0，独立虚拟机。使用普通 AppKit 文本框及随每次编辑改变宽度的窗口；用真实原生回调记录内容、尺寸、提交次数和无关字段。

旧版 a668d00 稳定复现：完整输入 Resize 中文🙂 时只得到 Re，窗口由 400 变为 420，工具返回几何变化及部分执行。原失败与状态文件保留。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/resizing-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `cb09d70f99d07acf`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/resizing-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)
