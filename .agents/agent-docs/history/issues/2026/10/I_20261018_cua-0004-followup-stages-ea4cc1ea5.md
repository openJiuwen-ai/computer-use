---
topics: ["window-observation"]
relations:
  follows: ["I_20261017_cua-0004-fca0e3b4f"]
sources: ["cua_issues:windows/issues/CUA-0004/issue.md#L53", "cua_issues:windows/issues/CUA-0004/issue.md#L56", "cua_issues:windows/issues/CUA-0004/issue.md#L58"]
---

# [Windows] exclusive 下读取已观察到的原生日期日历弹窗，会失去该弹窗并返回窗口已关闭 · 调查与处置补记

原卡 `CUA-0004` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 后续诊断与验收条件

原段落标明的日期。

优化端：接手定点修复，状态 fixing；变更、候选与未完成验收见 fix.md。尚未按 fixed 关闭。

原件 `cua_issues:windows/issues/CUA-0004/issue.md#L53`。

## 后续诊断与验收条件

原段落标明的日期。

C6 源码交接：实现已冻结，直接调用新 SDK／MCP 进程验证，无需插件更新或 Codex 重启。全量 1630 通过、90 跳过；本项交给测试端按原条件独立复核，保持 resolution / fixed_version 为 null。旧安装记录属于历史证据，当前入口、边界与清单见 ../../HANDOFF-20261018-C6.md。

原件 `cua_issues:windows/issues/CUA-0004/issue.md#L56`。

## 后续诊断与验收条件

原段落标明的日期。

验收关闭：用户授权同会话自行验收，冻结 C6 后已完成三个新原生日历进程及重置环境、旧窗口拒绝、模态和最小化恢复。补充真实 Explorer 菜单回归：独立 NOACTIVATE 菜单读取保持，移除已观察到的屏幕键盘遮挡后，当前弹窗图像内鼠标点击确实打开 README 属性；旧菜单明确失效，取消属性后读回原目录。源文件 272 个、驱动及实际模块 128 个均核对为同一 C6。该真实应用回归为一轮，不冒称三个 Explorer 冷启动；原生主链三轮的证据独立保留。具体错误、重置和限制见 verification.md。遮挡时错误归因不准确已另记 CUA-0014，不作为本项读取故障复发。该关闭不表示 CUA-0009 或整体 GA 已通过。

原件 `cua_issues:windows/issues/CUA-0004/issue.md#L58`。

[原记录 · \[Windows\] exclusive 下读取已观察到的原生日期日历弹窗，会失去该弹窗并返回窗口已关闭](I_20261017_cua-0004-fca0e3b4f.md) · [同月目录](INDEX.md)
