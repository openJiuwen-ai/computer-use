---
topics: ["window-observation", "architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-09/ax-control-resolution-design.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 从无障碍树到可操作控件：根因与改进方案

设计或调查。日期 2026-09-21 采用来源标明的日期。

> 阶段方案归档：保留原方案和当时状态，不表示所有目标均已实现。当前算法见总体设计，调用契约见 Agent API。

日期：2026-09-21。状态：已实现控件／编辑器绑定、关键 AX 查询状态保留和共享焦点解析。第 1–2 节记录修改前的根因；第 3–5 节保留设计依据，实际范围与验收见第 6 节。

## 验证及边界

项目源码：ApplicationAccess.swift 的 Target、attribute、settable、inputEditor、prepareInput、hasInputFocus、typeText，以及 ScreenCapture.swift 的 inputWindow。

.artifacts/optimization-20260920/inputbar-stage20-2/3-selected-cell.txt、4-before-cancel.txt、commands.jsonl：焦点冲突在准备前已存在。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-09/ax-control-resolution-design.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `59d2ab062bfc951f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/designs/2026-09/ax-control-resolution-design.zh-CN.md)

[同月目录](INDEX.md)
