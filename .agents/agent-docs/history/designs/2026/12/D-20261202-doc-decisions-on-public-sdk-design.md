---
topics: ["agent-integration", "architecture"]
sources: ["cua-docs:decisions/decisions-on-public-sdk-design.zh-CN.md"]
---

# 用公开 Computer Use SDK 实现 Decisions Harness

设计或调查。日期 2026-12-02 采用来源标明的日期。

建议把 Decisions 做成普通 SDK 客户。它的专长是把一条结果明确的指令变成一系列低成本选择。选定目标以后，同一个 App、同一个控件、同一个操作应有与普通 Agent 相同的定位、输入和回执语义。主 Agent 继续调用一次 app.delegate(instruction, inputs=..., window=...)，调用方无需参与中间的读取和选择。

仅用今天的公开 API，已经可以实现 AX 读取、选择控件、点击、单行替换、子树续页、指定窗口按键和根据回执继续执行。要把现有 Harness 整体替换掉，需要处理三个有实际影响的差异：AX 候选主要以展示文本交付，嵌套工具调用有两个截图消费者，多行全文替换需要可验证的选区。建议先在已有接口上跑通，再给普通 SDK 补经实验证明需要的通用能力。

## 验证及边界

2026-12-02 已在 decisions 工作树实现。普通同步入口为 app.delegate(instruction, inputs=..., window=...)。实际的只读 AX 集合命名为 obs.elements，用 row.handle 操作原控件，用 row.in_window(R) 在已有观察绑定上限定委托根窗口。截图通过 obs.frame 提供原图与 OCR，选定区域后才调用 frame.point()。坐标点击遵循可见像素。对已有确切窗口来源的按键使用 frame.press_key(key, window=source, within=R)。

普通 Python 与真实 stdio MCP 客户端均完成了隔离的 AppKit 订单任务。应用自身记录表单打开一次，普通 SDK 独立读回 001739。多行测试只派发一次粘贴，原生文本变更一次。Calc 在临时工作簿中写入八个单元格，四次使用子树续页。用保存的 XLSX 逐格核对公式与缓存值，得到合计 20 与 91。订单实机证据 · MCP 工具通道 · 多行替换 · Calc 文件核验

原件涉及 现有实现在哪里分叉、依赖方向与一次委托、现有 API 的三个缺口、1. 从一次读取中枚举 AX 候选、2. 让使用截图的 Agent 绑定自己看到的帧、3. 多行全文替换。

原件 `cua-docs:decisions/decisions-on-public-sdk-design.zh-CN.md`。 内容摘要 `29a743592330d8c5`。

[同月目录](INDEX.md)
