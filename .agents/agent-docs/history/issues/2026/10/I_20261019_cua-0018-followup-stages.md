---
topics: ["window-observation", "performance"]
relations:
  follows: ["I_20261019_cua-0018"]
sources: ["cua_issues:windows/issues/CUA-0018/issue.md#L22", "cua_issues:windows/issues/CUA-0018/issue.md#L30"]
---

# [Windows] 全桌面 UIA 目录补充超时后，已选窗口本次读取没有无障碍根 · 调查与处置补记

原卡 `CUA-0018` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 具体问题

原段落标明的日期。

已用最小慢目录提供方确认连带降级机制：C10 的正常窗口根为空时，独立只读探针在 48ms 内读到同一 HWND／PID 的完整文字。原始实机事件中哪个提供方阻塞仍未知，不影响对这一通用耦合机制的确认。冻结 C11 已通过三轮原生、三轮原浏览器场景、取消／退出／旧引用及业务回归后关闭，见 diagnosis.md、修复边界、验证记录 与 原始发现清单。

原件 `cua_issues:windows/issues/CUA-0018/issue.md#L22`。

## 状态历史

按原卡更新日编目，段落未给出独立日期。

2026-10-19：diagnosing / likely，记录实机失败及一次视觉兜底。

2026-10-19：最小原生复现及协议对照确认机制，ready → fixing；冻结 C11 后进入 verifying。执行者为用户授权的同一会话，不冒称其他会话独立验收。原始失败与后续测试脚本选择错误均保留。

2026-10-19：冻结候选的实际效果、原故障条件及相邻回归通过；全量1721项（1645通过、76跳过），闭环为 closed / fixed。只关闭目录补充的连带失效机制，不代表其他根缺失或整个 Windows 平台达到 GA。

原件 `cua_issues:windows/issues/CUA-0018/issue.md#L30`。

[原记录 · \[Windows\] 全桌面 UIA 目录补充超时后，已选窗口本次读取没有无障碍根](I_20261019_cua-0018.md) · [同月目录](INDEX.md)
