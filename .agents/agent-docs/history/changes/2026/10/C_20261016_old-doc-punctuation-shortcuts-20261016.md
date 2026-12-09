---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/punctuation-shortcuts-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 标点快捷键验收

研发或验收记录。日期 2026-10-16 采用来源文件或批次日期。

Finder 文件整理任务 run-004511 第 26 次调用在复制后执行 pressKey("super+[")，被公共校验拒绝，后续改用返回按钮才继续。系统菜单明确显示返回／前进为 ⌘[／⌘]。这是按键合同的表达缺口，不是窗口焦点、文件权限或动作派发失败；此前的复制仍已产生效果。

公共 Python、macOS、Linux 和 Windows 的按键表现同步加入 11 个基础标点键；模型继续使用原有 pressKey。原有准备、输入接收者边界、修饰键配对、取消和效果声明不变，不改成菜单动作或文字写入。严格语法保留 + 作为分隔符；美式布局的加号用 shift+=，原样 super++ 仍在输入前拒绝。详细管线见 SDD 12.24.16。

## 验证及边界

修复驱动 SHA-256 d33880c1e9c3a870fa03529f02854324d186573cf54f5e8f0987c768fe3f9940：

App 的 super+[／super+] 各触发一次原生菜单回调，页码先 1 → 0，再 0 → 1。

原件涉及 实现与依据、通用 AppKit 验收、Finder 真实界面、完整 VS Code Agent 任务、自动化回归与范围。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/punctuation-shortcuts-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `5e6b1d1bd430c3c3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/control/punctuation-shortcuts-20261016.zh-CN.md)

[同月目录](INDEX.md)
