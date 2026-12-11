---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D01-058-chrome-viewport-edge-clipping.zh-CN.md"]
---

# D01-058 Chrome 安全 DNS 视口边缘

原始问题快照 `D01-058-chrome-viewport-edge-clipping.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

原任务效果和范围均通过。同一 Chrome AX 开关真实经过 On → Off → On，提供方恢复为 OS default (when available)。Local State 由缺省写成显式 automatic，模板保持缺省。三次真实输入均为自有 PID 的进程定向事件，原有浏览器保持。 原任务结果 · 独立运行证据

首次点击模型选的是开关相邻的原生组 Element 122。当前命中落在网页主体，SDK 保留效果 none。明确滚动后点击同一 AXGroup t173 确实关闭，随后开关 Element 123/t174 成功恢复。因此模型选择欠精确，但这个组也是真实有效的点击目标。开始时组和开关都只剩视口最下面的 1 点高。组是 (374,828,595,1)，开关是 (988,828,27,1)，已确认的滚动视口底边在 y829。滚动后原组与原开关分别恢复为 41 点与 17 点高。 原生归档


来源 `cua_issues:historical/source-records/replay-200-20261108/D01-058-chrome-viewport-edge-clipping.zh-CN.md`。

[同月目录](INDEX.md)
