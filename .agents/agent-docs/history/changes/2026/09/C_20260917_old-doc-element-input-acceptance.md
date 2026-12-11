---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/element-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 元素输入实现与验收

研发或验收记录。日期 2026-09-17 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-17。新增 Element.typeText(text, { replace?: boolean })，保持一个 MCP 代码工具及 Computer → App → Element 结构。模型指定输入控件和输入意图，后端负责内部编辑器、窗口准备、焦点、选区、发送和结果检查。

## 验证及边界

新增可重复执行的 npm run test:element-input。它创建独立 AppKit 测试应用，覆盖 16 项实际界面检查：跨控件 Unicode 替换、普通替换、光标插入、选区替换、空串插入不删除、清空其他控件、旧引用拒绝、控制字符拒绝、只读控件拒绝、独立 focus 后按键输入、输入中焦点转移、应用自动改写文字、无效原生聚焦后的鼠标准备、嵌套容器输入、没有 AXPress 的按钮点击、应用拒绝原生动作时不重复点击。

macOS 虚拟机 shared 模式下 16 项通过。测试包含 50ms 间隔的独立桌面采样和应用事件日志；采样中真实前台 PID、物理鼠标位置、修饰键和剪贴板版本保持不变，应用处理输入时报告的真实前台 PID 也一致。最终采集了 403 个桌面样本和 151 条应用事件，桌面状态与事件中的前台 PID 均只有一个取值。合成窗口准备可能使目标应用内部认为自身 active，不能将这个内部标志等同于系统前台切换。

原件涉及 点击与动作回执、验收结果、LibreOffice 尚未解决的限制。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/element-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `8df68a2463195771`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/element-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)
