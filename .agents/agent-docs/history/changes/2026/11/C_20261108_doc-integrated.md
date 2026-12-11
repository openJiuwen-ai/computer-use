---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/runtime-4b313ac/integrated.zh-CN.md"]
---

# D01-058 组合候选

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

隔离分支从当前主线基线 94c66aeb68b47e956a6e0418a76902b3f2a219a3 建立，依次带入 c0b2d03、37d5d08 和 4b313ac。组合版 HEAD 为 4b313ac1123bba7a1463f857a8f7f83bea58b246。三项变更分别对应裁剪叶节点的原生显露、执行前保留原裁剪上下文，以及显露后在同次操作内部刷新仍要求精确点击原绑定。V1 范围 · V2 范围 · 内部刷新约束

V2 dcf3fad 已在 Chrome 156.0.8078.80 真实通过。执行时命中已变化，原目标先显露再定向点击，一次公开调用由 On 到 Off，Chrome Local State 保留预期，受保护窗口保持原样。组合版另行构建并签名，真实复跑结果以该版后续独立证据为准。V2 实机报告

原件 `cua-docs:evidence/replay-200-20261108/catalog/d01-058-clipped-element/runtime-4b313ac/integrated.zh-CN.md`。 内容摘要 `067b055ab3362c33`。

[同月目录](INDEX.md)
