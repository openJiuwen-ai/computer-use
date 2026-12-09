---
topics: ["agent-integration", "build-runtime"]
relations:
  verifies: ["I_20261207_2336_cua-0400-d12-038-insufficient-workspace-storage"]
sources: ["cua_issues:issues/CUA-0400/verification.md"]
---

# [macOS] 宿主磁盘不足中断 Blender 与 REAPER 产物写入和证据留存 · 复验

CUA-0400 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08 复核原批夹具和产物，归因为工作空间容量。故障来自同一台宿主磁盘容量不足。释放本批测试缓存后，Blender 对照图像完整，REAPER 重新导出完整录音。未来运行仍须单独记录可用容量和产物完整性，不能把磁盘错误视为业务动作未发生。

复核沿用原轮产品与证据。后续运行仍按当前源码和驱动版本独立记录。

tasks/D12-038/attempt-004/control/attempt.json

来源 `cua_issues:issues/CUA-0400/verification.md`。

[复验对象 · \[macOS\] 宿主磁盘不足中断 Blender 与 REAPER 产物写入和证据留存](I_20261207_2336_cua-0400-d12-038-insufficient-workspace-storage.md) · [同月目录](INDEX.md)
