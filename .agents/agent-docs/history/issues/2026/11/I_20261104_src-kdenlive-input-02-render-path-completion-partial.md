---
topics: ["target-binding", "input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/KDENLIVE-INPUT-02-render-path-completion-partial.md"]
---

# KDENLIVE-INPUT-02：渲染输出路径输入后接收者不可用，余文停止

原始问题快照 `KDENLIVE-INPUT-02-render-path-completion-partial`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

先核原 manifest，109-8d/D12-029 为 development。本轮仅该 dev；Audacity held边界未用于此案。独立 clean WT FF c7160651，worker02精确签名6899ec68，exclusive／INPUT0／KEYREF1／DETAILS1。c716只在终止连续性拒绝及配对清理后读取被保留的当次 raw 对象，默认关闭、输入 guard和路线不变；无拒绝时不能声称其失败快照分支已实际验收。

既有current03已是自有 cold进程＋More options窄框的完整正证，故本轮不重复其2候选条件。新 PID32805，以CLI已声明 --config 指向自有新配置／新工程，复用封存 dev12秒媒体／时间线，只换本轮别名和documentid。02原来5真实[本机路径]；只新建37owned空目录后为42真实目录／43entries，所有旧entry lstat保持不变。这只是普通文件系统补全候选环境，不等于已证GUI42行、相同候选或同一历史配置；没有人工失焦／耗尽。


## 定位或复核

worker02，Root df5a720a 完整等价源码 19408ccc / 签名 driver d8f43c14b1126b0d7c2394ad35f819a21cc392a82e573189dc9015846e19a083，Kdenlive 26.08 arm64，exclusive，INPUT 诊断未开启，KEYBOARD_REFUSAL 仅现有被动缓存诊断。

本轮仍未复现原触发，状态保持待归因/未修复，不以完整输入关闭旧问题。 窄框/More options差异已消除，但旧候选环境仍不同（本轮只读观测 [本机路径] 目录2个，旧补全后态42行）；原attached children -25202/legacy11停止状态未自然重现，没有新的通用机制修复依据。本轮无生产代码、无新构建、不重复暖态或getter/keycode微探针。


来源 `cua_issues:historical/source-records/cua-dataset/KDENLIVE-INPUT-02-render-path-completion-partial.md`。

[同月目录](INDEX.md)
