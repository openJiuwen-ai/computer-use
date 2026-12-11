---
topics: ["input-routing"]
sources: ["cua-docs:evidence/replay-200-20261108/verification/native-input-stage-count-correction-20261109.zh-CN.md"]
---

# 独立原生输入计数补证

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

D13-032 第二次实际复放的原始 JSONL 揭示，多个 input_activity 行的诊断 kind 位于第 420 字节之后。此前几个派生汇总为降低 AX 大行解析开销，只在前 420 字节搜索诊断种类，造成计数偏低。新的流式扫描检查完整诊断行，并从同一完整归档独立提取每条 native execute 终态。原 release 所引用的归档和证据字节保留，以下实际计数用于后续引用。 可重复原始扫描

实际复放 · 完整 stage=input · 定向 / AX · 目标 PID · Native execute

原件 `cua-docs:evidence/replay-200-20261108/verification/native-input-stage-count-correction-20261109.zh-CN.md`。 内容摘要 `1642dd79c9741451`。

[同月目录](INDEX.md)
