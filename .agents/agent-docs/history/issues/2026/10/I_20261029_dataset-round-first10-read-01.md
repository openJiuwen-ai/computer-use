---
topics: ["window-observation"]
relations:
  related: ["I_20261209_src-first10-read-01-unique-root-selection"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-60", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#historical_first10_fixes-1"]
---

# [macOS] 批次复盘 · FIRST10-READ-01：唯一工作窗口要求重复选择

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已验证解决。归属：项目观察／实例归属查询。发现及验证日期：2026-10-28。关联任务：D01-001、003、004、005。

状态依据 · 首次读可自动锚定唯一根，仍展示附属不完整；多根/未知父边界保留。

余项 · 相邻Finder临时surface身份问题未证明同根因，不归此卡。

## 早期修复复核

改动 · 公共 interaction/query/instances：唯一根及已有父链已确证、缺口仅来自 macOS 附属 surface 遍历时自动锚定该根；保留不完整说明。

验证等级 · 历史：实机原操作已验证

实测范围 · 2026-10-28 新 SDK worker 首次普通读取系统设置，直接返回唯一工作窗及嵌套弹窗；无需再选同一个候选。

未验范围 · 不声明目录、当前输入窗或模态关系完整；未知父链、多根及其他发现缺口仍要求显式选择。本次离线审计没有重跑。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-60`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#historical_first10_fixes-1`。

[相关 · FIRST10-READ-01：唯一工作窗口要求重复选择](../12/I_20261209_src-first10-read-01-unique-root-selection.md) · [同月目录](INDEX.md)
