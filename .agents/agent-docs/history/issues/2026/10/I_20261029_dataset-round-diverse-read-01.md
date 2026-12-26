---
topics: ["target-binding"]
relations:
  related: ["I_20261028_src-diverse-read-01-windowless-selector-expired"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-35"]
---

# [macOS] 批次复盘 · 发现流程在已知进程失效后仍发布旧运行实例

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已修复待实机复验，机制／构建／新candidate封包通过，待实机复验；D01-002任务通过不关闭本问题。首次原根销毁保护及旧名称句柄拒绝均保留为正常边界，不计为缺陷。

状态依据 · 本流程收到 exact selector 的结构化 stale/effect none 后不再发布旧 running 引用；普通采集缺口保留说明，无同名改绑/新增RPC。

余项 · 候选未实机捕获 apps→surfaces 失效竞态；旧根/名称拒绝属正确边界，任务恢复完成不关闭本缺陷。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-35`。

[相关 · DIVERSE-READ-01：发现流程在已知进程失效后仍发布旧运行实例](I_20261028_src-diverse-read-01-windowless-selector-expired.md) · [同月目录](INDEX.md)
