---
topics: ["project-evolution"]
relations:
  related: ["I_20261028_src-diverse-write-07"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-44", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-18", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-11"]
---

# [macOS] 批次复盘 · DIVERSE-WRITE-07

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已修复待原场景复验；OpenPanel 同机制对照首次成功。

状态依据 · 重复content-boundary校验已去除；104字符候选一次完整，baseline部分输入；保留首次selection与逐字验证。

余项 · 原SavePanel相同初态复验、其它长度/应用耗时仍无保证。

## 归因审核

类别 · 项目确定问题

现象 · 长路径replace每字符重复完整校验消耗预算

证据结论 · 已去除无中间副作用的重复校验；原prefix不重放，OpenPanel104字首次成功

当时状态 · 原SavePanel仍待同初态复验

仍待验证 · 新Inkscape短文件名未变不等于同长替换缺陷重现

## 正式轮修复复核

改动 · 原生NativeReplacementUnit去除每字符前无间隔重复完整验证，期限/逐字符校验/部分派发边界保留

验证等级 · 仅相邻场景

实测范围 · OpenPanel同初值/tmp与104字符路径，baseline30385ms仅48字符；8c23一次28043ms完整104字符，无补齐/Return

未验范围 · 原SavePanel相同初态尚未验证；28秒余量有限，不能称原故障全部解决

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-44`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-18`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-11`。

[相关 · DIVERSE-WRITE-07](I_20261028_src-diverse-write-07.md) · [同月目录](INDEX.md)
