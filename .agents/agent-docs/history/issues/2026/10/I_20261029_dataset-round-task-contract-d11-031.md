---
topics: ["architecture"]
relations:
  related: ["I_20261209_src-task-contract-d11-031"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-104"]
---

# [macOS] 批次复盘 · TASK-CONTRACT-D11-031：指定字体缺少已要求的宽度轴

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待解决（任务合同／fixture／验证）；本轮仅离线复核，未执行本任务，不声称SDK或应用已失败。

状态依据 · 最新scope仍requires_review：指定Source Sans3材料要求wght+wdth，现有官方元数据仅证明wght；horizontal scale不等于wdth。

余项 · 核对实际字体fvar/version/轴范围；若缺wdth须显式换确有两轴字体或修验收，不能以静态字体/压缩冒充。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-104`。

[相关 · TASK-CONTRACT-D11-031：指定字体缺少已要求的宽度轴](../12/I_20261209_src-task-contract-d11-031.md) · [同月目录](INDEX.md)
