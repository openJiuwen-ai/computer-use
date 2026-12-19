---
topics: ["window-observation"]
relations:
  follows: ["I_20261208_0742_cua-0449-accessibility-query"]
sources: ["cua_issues:issues/CUA-0449/issue.md#L42"]
---

# [macOS] Fiji 已载入校准体数据却无法完成原生 AX 查询 · 调查与处置补记

原卡 `CUA-0449` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

应用或平台约束。阶段为原生 AX 提供方通信。

独立进程直接查询同一前台 Fiji 的 AXWindows 与 AXMenuBar，都返回 -25204。16 位输入本身由原生程序读回。该次缺失发生在系统与 Fiji 的原生 AX 通信阶段。

Apple 将 -25204 定义为消息不能完成。独立调用同样失败使 SDK 公共观察采集路径不再是这次 AX 缺失的必要条件。原生首次触发阻塞的源头仍需隔离，也没有把此处直接归并为后来的 Java3D 锁等待。

原件 `cua_issues:issues/CUA-0449/issue.md#L42`。

[原记录 · \[macOS\] Fiji 已载入校准体数据却无法完成原生 AX 查询](I_20261208_0742_cua-0449-accessibility-query.md) · [同月目录](INDEX.md)
