---
topics: ["window-observation", "verification"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261207_2336_cua-0400-d12-038-insufficient-workspace-storage"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D12-011-render-truncated-and-evidence-write-failed"]
---

# [macOS] D12-011-render-truncated-and-evidence-write-failed · 候选版的原任务复测先完成三份录音和工程保存，首次导出受磁盘空间不足影响，实际只能读到 6.037 秒。保留截断文件和三份录音，释放测试缓存后从未修改的工程仅重新导出，验收通过。

任务 `D12-011`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · recovered_environment

原台账责任判断 · The host disk filled while writing a REAPER render and its task evidence.

范围 · 候选版的原任务复测先完成三份录音和工程保存，首次导出受磁盘空间不足影响，实际只能读到 6.037 秒。保留截断文件和三份录音，释放测试缓存后从未修改的工程仅重新导出，验收通过。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D12-011-render-truncated-and-evidence-write-failed`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] 宿主磁盘不足中断 Blender 与 REAPER 产物写入和证据留存](I_20261207_2336_cua-0400-d12-038-insufficient-workspace-storage.md) · [同月目录](INDEX.md)
