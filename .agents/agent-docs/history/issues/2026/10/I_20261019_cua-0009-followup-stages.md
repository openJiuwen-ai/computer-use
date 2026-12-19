---
topics: ["input-routing"]
relations:
  follows: ["I_20261018_cua-0009"]
sources: ["cua_issues:issues/CUA-0009/issue.md#L18", "cua_issues:issues/CUA-0009/issue.md#L27"]
---

# [macOS] 豆包指定草稿普通输入派发后仍空，Codex普通输入可达 · 调查与处置补记

原卡 `CUA-0009` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 原子操作对照复核（2026-10-19）

原段落标明的日期。

分别判定：Element输入为D，App输入为A。 原Element.typeText与Codex App.typeText作用范围不同，不能直接配对。后续BG02／BG03确有一次App输入对一次App输入的暖态差异；Codex之前坐标准备、项目继承已清空暖态的事实保留，不能外推冷态。修复后两次App ASCII和一次Element中文完整的实测结果保留；只有App条目有对应Codex成功记录。

本次只复核历史证据，没有新增实机操作或修改产品；项目复验、恢复能力、优先级与处置分别保留。

原件 `cua_issues:issues/CUA-0009/issue.md#L18`。

## 当前结论：有限范围修复已验证

原段落标明的日期。

关闭本卡揭露的普通远端应用 AX 身份被直接当作键盘事件端点的推断缺口。正式 MCP 的候选 319f436c 中，豆包暖态的两次 App ASCII 输入和一次指定 Element 中文输入均完整进入目标草稿，双方图树核对，正文各只发送一次。冻结四文件源码已采纳，运行二进制未在采纳期间替换；没有提交或发布版本。

原件 `cua_issues:issues/CUA-0009/issue.md#L27`。

[原记录 · \[macOS\] 豆包指定草稿普通输入派发后仍空，Codex普通输入可达](I_20261018_cua-0009.md) · [同月目录](INDEX.md)
