---
topics: ["performance"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/d16-038-native-surface-getter-probe.zh-CN.md"]
---

# D16-038 窗口目录超时的原生定位

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原始签名运行是 SDK bbc5ba2ee61f516347b1c4dbcd0660eb664c7097、驱动 SHA-256 811ccb52f486253fcf429fd4eef088013032e16a3b19462a0cdc09440a29f98f、自有 QGIS PID 78765。对照当前精确 277319811595847e680300891ffad1b4bef08b5e，Sources/Read、Sources/Runtime、WindowGeometry.swift 三处 Git diff 为空。主机的只读错误分类已修正，原生采集代码与阻塞归因独立。以下行号取压缩包中唯一 JSONL 解压后的行号。 原生档案 · 此前原始链及回执归因 · 只读分类实测

2401 · 第二次 Close 前目录返回，42.5 ms，windowMembership 0.7 ms，AXChildren 仍有 -25202。

## 验证及边界

2408、2409 · 第二次 Close 在本身的原生边界内派发一次并完成 finish。

原件涉及 可定位到的边界、最小诊断实验。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/d16-038-native-surface-getter-probe.zh-CN.md`。 内容摘要 `227a828ff5fa86ba`。

[同月目录](INDEX.md)
