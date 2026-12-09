---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/mvp/computer-use-mvp.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# Computer Use 第一版：最小可用方案

设计或调查。日期 2026-09-10 采用来源标明的日期。

读取应用状态可能后台启动应用，但不保证显示窗口 · skill；本会话打开 BOSS 后另做了 Raise · “打开应用”需要绕到 AX 动作 · open_app 明确启动/复用并请求激活，get_state 只观察

按键按应用定向发送，不能触发全局快捷键 · skill；本会话纯截图打开计算器时走了 Finder 应用目录 · Spotlight 等系统入口不好使用 · 键盘和坐标鼠标统一进入系统输入流

## 机制与选择

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-10 · 设计提案，尚未实现驱动。

原件 `cua-programmatic-toolkit:docs/archive/designs/mvp/computer-use-mvp.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `9481334349085b95`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/designs/mvp/computer-use-mvp.zh-CN.md)

[同月目录](INDEX.md)
