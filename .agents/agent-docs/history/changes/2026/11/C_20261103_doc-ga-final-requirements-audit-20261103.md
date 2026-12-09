---
topics: ["project-evolution"]
sources: ["cua-docs:ga-final-requirements-audit-20261103.zh-CN.md"]
---

# [macOS] macOS SDK GA 阶段 0–5：最终要求与证据核对

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

> 后续复核修正（2026-11-03）：本文“未发现未闭合必需工作”的总括结论已被目标完成度复核修正。当前应保留捕获图像 drag 的已知选路差异和本轮原腾讯会议受影响链的组合验收缺口；GA 前三个修复的实机证据仍有效。下文证据及当时结论保留用于追溯，不作为整体 GA 已完整达成的当前依据。

日期：2026-11-03。依据为已接受的增量改进主方案，尤其 0.1–0.2、1、6.5、9–11 节；当前状态由实施记录负责。

## 验证及边界

用户已明确允许本轮自有临时窗口的全局鼠标／键盘验收。主代理执行以下两链，本审查成员读取原始 result.json 及 coarse fixture 的 state.json，没有代执行。两链实际 SDK 均为 v3 site-packages，driver 均为 bef01e…70ffc，allow_global_input=true。先前文档“等待授权”是当时的历史状态，不应继续当作当前阻塞理由。

全局输入的键／鼠事件确实来自 CGEvent.post.cghidEventTap，并不是因窗口已在前台而推断。上表默认不宣称恢复先前鼠标位置或前台；第三档允许该实际影响，清理只释放本轮持有输入与自有资源。coarse 的全局 mouseUp 属于 cleanup 阶段；主代理只纠正了旧 harness 将其归为 input 的断言，没有为通过这两链改生产机制。

原件涉及 1. 审查范围与证据口径、2. 阶段产物核对、3. 已接受关键约束的落点、4. 未发现必需缺口，不等于无限覆盖、5. 用户授权后的第三档实测与独立只读复核。

原件 `cua-docs:ga-final-requirements-audit-20261103.zh-CN.md`。 内容摘要 `38c2edd0b63415a4`。

[同月目录](INDEX.md)
