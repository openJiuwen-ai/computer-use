---
topics: ["window-observation", "architecture"]
sources: ["cua-programmatic-toolkit:docs/proposals/ax-control-resolution-design.zh-CN.md", "document-revision:53377d6238dc9260170d5327049e97cda714ff89"]
---

# 从无障碍树到可操作控件：根因与改进方案

设计或调查。日期 2026-09-21 采用来源标明的日期。

日期：2026-09-21。状态：已实现控件／编辑器绑定、关键 AX 查询状态保留和共享焦点解析。第 1–2 节记录修改前的根因；第 3–5 节保留设计依据，实际范围与验收见第 6 节。

本篇聚焦 AX 的读取、解释、动作选择和效果判断。补充普通桌面输入方案，不以切换虚拟机或全程截图替代 AX 路径的修正。

## 验证及边界

项目源码：ApplicationAccess.swift 的 Target、attribute、settable、inputEditor、prepareInput、hasInputFocus、typeText，以及 ScreenCapture.swift 的 inputWindow。

.artifacts/optimization-20260920/inputbar-stage20-2/3-selected-cell.txt、4-before-cancel.txt、commands.jsonl：焦点冲突在准备前已存在。

原件 `cua-programmatic-toolkit:docs/proposals/ax-control-resolution-design.zh-CN.md`。 版本 `53377d6238dc9260170d5327049e97cda714ff89`。 内容摘要 `43e6cd6f404429d0`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53377d6238dc9260170d5327049e97cda714ff89/docs/proposals/ax-control-resolution-design.zh-CN.md)

[同月目录](INDEX.md)
