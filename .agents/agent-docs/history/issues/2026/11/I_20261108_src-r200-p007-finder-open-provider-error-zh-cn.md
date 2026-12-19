---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P007-finder-open-provider-error.zh-CN.md"]
---

# R200-P007 · Finder 打开目录有实际效果但原生返回错误

原始问题快照 `R200-P007-finder-open-provider-error.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D02-001 正式模型运行两次复现历史 CALIB-WRITE-01。原生 AXOpen 返回 -25205，派发状态 unknown，清理完成。所附同一窗口观察已进入 Atlas-Project 或 Design。模型继续执行，未重发，三级目录独立验收通过。

两个原项都有明确的 AXURL 文件身份。同一窗口导航后的根 AXURL 不受支持，AXDocument 缺失。可见标题、窗口关联和导航顺序提供了真实任务证据，SDK 当前的后态采集没有足够强的同一文件身份来把错误转成确认效果。下一次仅对原窗口诊断标准 AXProxy 能否返回原生文件 URL。仍应保留原生错误及禁止重放，不能由标题相同或错误码推断成功。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P007-finder-open-provider-error.zh-CN.md`。

[同月目录](INDEX.md)
