---
topics: ["window-observation", "agent-integration"]
relations:
  related: ["I_20261209_src-holdout-read-02-vscode-fallback-output-limit"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-76", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-4"]
---

# [macOS] 批次复盘 · HOLDOUT-READ-02: VS Code 展示降级膨胀后 MCP 丢失整次观察交付

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已验证解决（D13-004／D13-008原两场景，2026-10-28；极限预算兜底由机制测试覆盖）。2026-10-28 holdout round 结束后的离线诊断；不作为该固定 round 的预先修复输入。D13-004 最终任务通过仍保留本问题；D13-008 目标冲突未确认另见 HOLDOUT-STATE-01。初次诊断仅离线；后续源码修复与实机验收见文末。原始 runs/events 未改写。

状态依据 · visualLabel独立节点保留+bounded MCP分页/图交付；dfe新owned两例15165/28315字节且1/2图，无fallback/limit。

余项 · D13-008保存目标冲突另STATE01；不以交付修复证明输入焦点因果或整任务pass。

## 正式轮修复复核

改动 · 公共展示merge_owned_passive_content保留被引用节点及producer标签语义；MCP预算受限时使用原Observation续读，硬限不提高

验证等级 · 实机原操作已验证

实测范围 · D13-004 read(both) 交付 15,165 UTF-8 字节与 1 图；D13-008 原双 scope 同次交付 28,315 字节与 2 图；均无 Presentation fallback / Output limit。输入文件哈希未改。

未验范围 · 极限预算和强制fallback仅机制测试；任务冲突和后台保存分别验收

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-76`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-4`。

[相关 · HOLDOUT-READ-02: VS Code 展示降级膨胀后 MCP 丢失整次观察交付](../12/I_20261209_src-holdout-read-02-vscode-fallback-output-limit.md) · [同月目录](INDEX.md)
