---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/firefox-frozen-local-first-call.zh-CN.md"]
---

# Firefox 三个冻结原任务的本地准备与首调用核对

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

三项的冻结定义和本地输入已在宿主逐字节核对，Worker02 有既有的文件投放回执。D01-045、D01-047 各有一个原始素材。D01-048 冻结素材列表为空，现有 HTML 是操作者用于建立合法初态的本地素材。宿主核对未启动 Firefox、未接触客体、未触发授权，不计入新执行。 核对脚本 · 宿主结果

每项正式运行前都需要独占客体和该任务专用、可丢弃的 Firefox 159.0.1 profile。若选用已初始化的专用 profile，先核对该任务的初态。新 profile 曾实际显示 Firefox 使用条款，此时记录准备阻塞，不写接受偏好或借用现有用户 profile。D01-049 的长寿命私有 QA profile 不用于本站点清除或删除操作。首读记录唯一 owned Firefox PID、启动时间、CG、当前前台、profile 绝对路径和实际 SDK／驱动版本。最近的 Worker02 文件投放记录为 b4bbcfa／5fa79e15…，正式运行仍需核对本次固定运行时。

原件涉及 D01-045 · PDF 处理程序、D01-047 · 两个下载视图比较、D01-048 · 仅清除 localhost。

原件 `cua-docs:evidence/replay-200-20261108/catalog/firefox-frozen-local-first-call.zh-CN.md`。 内容摘要 `6e97a32d10dbe7f2`。

[同月目录](INDEX.md)
