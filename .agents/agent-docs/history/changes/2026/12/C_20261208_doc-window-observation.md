---
topics: ["window-observation", "agent-integration"]
sources: ["cua-docs:evidence/os-omni-macos-rsi-20261208/window-observation.zh-CN.md"]
---

# 从窗口捕获到 Agent 能据以操作的观察

研发或验收记录。日期 2026-12-08 采用来源文件或批次日期。

OS-Omni macOS 15.2 的实机记录显示，同一次读取可以在窗口捕获、文字识别、公开交付三个不同位置失去信息。应从调用方收到的内容追溯，保留同一个请求、窗口和图像的身份。原任务最终完成与否另由应用终态和官方评分验证。本批逐题记录 · 已有的观察交付与代际约束

TextEdit、LibreOffice 等窗口已产生主图，Agent 实收零张 · 同一原生请求先返回主窗像素，刷新窗口目录后出现带 WindowSharingSessionButton 的系统状态附窗，随后对子窗的截图超时。Wireshark 的 Conversations 显式单窗读取也复现这一时序，两次请求有不同目标。 · 主图成功后仍交付该附窗的状态树，依据窗口关系和实际控件识别共享状态附窗。相邻的普通业务按钮、错根与显式独立读取继续按各自条件处理。TextEdit 及近邻 · Wireshark 原始时序

原件 `cua-docs:evidence/os-omni-macos-rsi-20261208/window-observation.zh-CN.md`。 内容摘要 `53eed9f9c4ea0bac`。

[同月目录](INDEX.md)
