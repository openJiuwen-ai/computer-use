---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-native-breakdown.md"]
---

# 大树鲜读基线的原生与外围时间拆解

研发或验收记录。日期 2026-11-07 采用来源文件或批次日期。

这五次约 5.1–5.4 s 的鲜读，不是“AX 采集等满 5 s”。每次只有六条串行 command：begin、surfaces、finish、begin、nodes、finish；没有截图。原生节点采集均 complete=true，1029 个原生记录，采集区间只有 425–476 ms。最终操作 partial 来自目录的附属内容发现缺口，不能误写成节点采集超时。

每次 nodes 的 native 总计时约 922–990 ms，已包含原生发布编码、最终 JSON 编码与 stdout 写出；完整调用剩余大量时间位于 Python 接收／校验、事实构造、规范化、展示和交付等路径。日志尚未足够细分每段的 CPU、GC 与等待，因此不能把所有差额称为 Python CPU，也不能断言都能删除。

原件涉及 五次原始样本、代表调用 execution 5 的包含关系、计时定义的源码依据、对剩余热点和下限的判断。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/large-tree-native-breakdown.md`。 内容摘要 `f1f1559d33d67002`。

[同月目录](INDEX.md)
