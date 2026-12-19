---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/control/replacement-selection-passive-diagnostics.zh-CN.md", "document-revision:99b5ae94f980560ff416ab1c7ae2031ad2c5a8c1"]
---

# [macOS] macOS replacement 选区的被动诊断

研发或验收记录。日期 2026-10-30 采用Git 提交日期。

VMRUN-INPUT-04 的原日志能证明后端已聚焦原 height 控件、选区 setter 返回成功，以及首内容前的全文选区证明失败；没有记录判定使用的真实 count/range。因此保留根因未知，不以额外 focus、延长等待或重放作为修复。

COMPUTER_USE_DIAGNOSE_INPUT=1 现在为每次原生键盘 replace 创建一个局部 NativeReplacementDiagnostics。关闭时不创建记录器或 observer。它复用已有读取的返回值与 receiver 样本，不查询 AX、不写属性、不等待或改变准入、异常、派发与 cleanup。

原件涉及 回归与范围。

原件 `cua-programmatic-toolkit:docs/research/control/replacement-selection-passive-diagnostics.zh-CN.md`。 版本 `99b5ae94f980560ff416ab1c7ae2031ad2c5a8c1`。 内容摘要 `fc7803bdfbe70431`。

[同月目录](INDEX.md)
