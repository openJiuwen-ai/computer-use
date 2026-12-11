---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D01-053/attempt-001/control/chrome-operator.zh-CN.md"]
---

# D01-053 · Chrome 默认浏览器标签持久性

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本例原始输入没有文件素材。原版 agent/prompt.md 保持 SHA-256 be9ce6d24bd341c52049330182d0ba054da55c123cbccea1fd595f248c6a55c8。冻结定义 SHA-256 为 c8a41718b25b060c4bd64a0a94a78a154bf41445fabfebf0bed331347b6d7657。

仅在 Worker01 独占租约明确交接后执行。保留原有 Chrome 主进程的 PID、启动时刻和真实窗口 ID。特别保留 D01-059 所见的保护窗口 PID 413／Window 90，现场如有变化以新的准备基线为准。

## 验证及边界

分别从同一模型运行的首次设置标签读取、实际关闭操作和重新打开后的读取取证。验证两个标签文本的精确一致与同一自有 profile。独立复查时可读取最终页，不能把核验人的另一次重开当作模型完成证据。Chrome 状态与 HTTP／HTTPS handler 分别取证。

在收尾后再次运行同一只读 helper，保存 evidence/chrome-system-handlers-after.json。下面的宿主比较限定 scheme 到应用的映射，允许当前进程清单和时间发生正常变化。

原件涉及 实际准备、独立验收。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D01-053/attempt-001/control/chrome-operator.zh-CN.md`。 内容摘要 `75467c9e4505c299`。

[同月目录](INDEX.md)
