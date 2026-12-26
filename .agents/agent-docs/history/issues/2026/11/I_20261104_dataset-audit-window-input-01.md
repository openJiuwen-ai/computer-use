---
topics: ["input-routing", "window-observation"]
relations:
  related: ["I_20261030_src-window-input-01-membership-expiry-after-read"]
sources: ["cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-486"]
---

# WINDOW-INPUT-01：窗口坐标点击在目录刷新后被membership校验拒绝

2026-11-04 的数据集卡片审查，按该批次记录各阶段结论。

## 当时的状态核验

状态 · 已解决

结论 · 资源后真实共享子窗范围不一致机制已修复b69146ce/8f95778b，首次读取稳定纳入正确child，原Window坐标点击首效且cover/guard哨兵不变。

来源 `cua-dataset:reports/2026-11-04-issue-status-audit/issues.csv#row-486`。

[相关 · WINDOW-INPUT-01：窗口坐标点击在目录刷新后被membership校验拒绝](../10/I_20261030_src-window-input-01-membership-expiry-after-read.md) · [同月目录](INDEX.md)
