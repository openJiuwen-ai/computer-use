---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/design/windows-read.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# [Windows] Windows 原生读取方案

设计或调查。日期 2026-10-28 采用Git 提交日期。

更新于 2026-10-16。本文描述 Windows 读取实现（2026-10-23 采集响应迁移至协议 6，Python 入口生成统一 NativeObservation）、选择依据和验收边界。目标是让模型理解实际界面：保留可操作控件、文字、包含与标签关系、窗口、选区和不完整状态；原生层提供事实，公共 Python 层负责组织和压缩。shared 读取不主动激活、聚焦、选择、滚动或修改目标。Windows exclusive 的宿主已授权全屏接管：读取已绑定窗口前可恢复最小化窗口，UIA 内容采集可准备其前台；不发送文字或点击来试探，不切回之前的窗口。

Windows 原生层全部使用 C#：主程序监督原生工作进程，独立截图程序读取像素；使用系统自带 .NET Framework 4.8、UIA、Win32 与 WinRT；不需要在 Windows 原生驱动中再运行 Python。Python SDK 是跨平台公共层，与驱动通过已有 JSON Lines 协议交互。本文不更改 Computer → App → Element 或写入策略。概览见读取与展示，实际验证见Windows 读取验收。

## 验证及边界

NativeRead.cs · 查询、图遍历、关系、分页与结果状态

NativeReadSchema.cs · 原生属性及所需 Pattern 映射

原件 `cua-programmatic-toolkit:docs/design/windows-read.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `ee8c3b11ddd627f7`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/design/windows-read.md)

[同月目录](INDEX.md)
