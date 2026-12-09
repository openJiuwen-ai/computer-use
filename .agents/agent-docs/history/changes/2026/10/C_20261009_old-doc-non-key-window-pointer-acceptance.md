---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/non-key-window-pointer-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 普通层级浮窗的鼠标输入（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

第 8 题原始提示复测揭露了前台辅助的一处遗漏：Character 对话框中的颜色面板可读、可截图，但无论点击元素还是截图坐标，均报“无法建立目标前台窗口”。27 次调用、6 次外层错误后停止该轮；未保存文件，不计通过。完整轨迹和七张不同截图已审查。

## 机制与选择

该色板是 WindowServer 中 layer=0 的窗口，不是系统 popup 层级。应用被激活后，AXFocusedWindow 继续指向 Character；色板仍是该坐标实际命中的鼠标窗口。之前只对已经在前台的鼠标目标及已声明 popup 层级做了区分，后台普通层级面板仍走“目标必须获得键盘焦点”的等待条件。

现在，临时前台准备也按输入种类验证：有原生命中结果时，鼠标路线要求目标应用在前台、该坐标命中准确窗口；不能用另一个窗口的焦点否定这个鼠标目标。发送每个鼠标按钮前仍复核窗口、坐标、遮挡、归属和用户按键状态。原生命中查询不可用时保留原来的焦点准备与后续几何检查，没有把 unknown 当作命中。

## 验证及边界

先扩展通用 AppKit 夹具：面板位于普通窗口层级，不能成为 key/main window，应用在后台。旧版在派发鼠标前复现同一拒绝；新版真实 mouseDown 恰好发生一次，点击当时键盘窗口仍是文档，随后恢复原前台。向同一面板 typeText("WRONG") 仍被拒绝，文档文字保持 untouched。此前已在前台的 popup 层级场景也通过。

真实回归通过相同 MCP ExecutionSession 读取失败现场，点击 Dark Red 2 一次。色板关闭，父对话框的 Value 变为 Dark Red 2，实际截图的预览变为深红；随后 Cancel，没有保存或更改原文件。五次调用无错误，文件哈希不变。3,343 个桌面样本覆盖首尾，最大间隔 56ms，起止前台与指针相同。它是机制回归，不是完整任务通过。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/non-key-window-pointer-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `d57aa9660bd0ff28`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/non-key-window-pointer-acceptance.zh-CN.md)

[同月目录](INDEX.md)
