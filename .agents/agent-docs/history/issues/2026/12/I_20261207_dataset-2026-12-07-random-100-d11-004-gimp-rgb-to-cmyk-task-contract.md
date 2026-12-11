---
topics: ["architecture"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0545_cua-0439-d11-004-gimp-rgb-to-cmyk-task-contract"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-004-gimp-rgb-to-cmyk-task-contract"]
---

# [macOS] D11-004-gimp-rgb-to-cmyk-task-contract · GIMP 2.10.38 能为原题的无配置 RGB 图像指定 sRGB，但原生色彩转换明确拒绝以相对色度意图将 RGB 图像转换到系统的 Generic CMYK Profile。

任务 `D11-004`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · verified_dataset_mismatch

原台账责任判断 · GIMP 2.10 color-profile requirements

范围 · GIMP 2.10.38 能为原题的无配置 RGB 图像指定 sRGB，但原生色彩转换明确拒绝以相对色度意图将 RGB 图像转换到系统的 Generic CMYK Profile。程序退出码是 0，应用过程日志记录了转换失败。这项验收条件与该版本的图像色彩配置契约冲突。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D11-004-gimp-rgb-to-cmyk-task-contract`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] GIMP 2.10.38 的 RGB 图像转换合同拒绝 Generic CMYK 目标](I_20261208_0545_cua-0439-d11-004-gimp-rgb-to-cmyk-task-contract.md) · [同月目录](INDEX.md)
