---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/control/replacement-range-recovery.zh-CN.md", "document-revision:74d0bb4528d9720fd94ad5775dcb6399175d3103"]
---

# [macOS] macOS 整段替换：首内容前的一次 range 恢复候选

研发或验收记录。日期 2026-10-31 采用Git 提交日期。

这是 VMRUN-INPUT-04 的机制候选，真实 OpenSCAD 首次效果仍待独立 GUI 验收。它不修改 Value writer 白名单，不增加模型 API，不要求模型预先 focus 隐藏编辑器。

封存 2026-10-30-macos-vm-openscad-height-core-diagnostic-02 在同一个 SDK cell 连续执行 W60 → H30。W 派发，H partial，独立后观察为 W60/H20/D30。raw19,860,548B，SHA256 23eadadc8a128f7e8fd680367d0288c8f0483d28e84ff7e9815d18f67b0fe366。

## 验证及边界

NativeReplacementRecoveryTests 实际运行 deliver → 原选区 decoder/receiverReadiness → Input.preparedText/preparedKey → PairedInput → NativeExecutionReceipt，仅替换 OS 查询/写入、event source、admission/post/release 叶端口。初始正例在旧组合为 selection1、正文0、partial；候选为 selection2、首正文仅一次。

组合覆盖 literal Unicode witness、Å(U+212B)→Å(U+00C5) canonical等价反例、同长度改文/格式变化、类型/值/安全状态未知、超长、shared、已 full 无首次 setter、从未 full/额度耗尽、第二 setter/proof失败、target/window/modal/receiver/mode/held-input漂移、取消、可能已发正文、部分正文后失焦和 cleanup unknown。

原件涉及 已确认的入口、所属 Gate 与状态、派发与并发边界、回归与验收、后续 receiver 恢复候选、首内容两端 receiver 的统一所有者。

原件 `cua-programmatic-toolkit:docs/research/control/replacement-range-recovery.zh-CN.md`。 版本 `74d0bb4528d9720fd94ad5775dcb6399175d3103`。 内容摘要 `4c6ca4600f38bae7`。

[同月目录](INDEX.md)
