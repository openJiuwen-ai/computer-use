---
topics: ["project-evolution"]
relations:
  follows: ["I_20261121_cua-0231-vscode-find-depth"]
sources: ["cua_issues:issues/CUA-0231/issue.md#L36", "cua_issues:issues/CUA-0231/issue.md#L40", "cua_issues:issues/CUA-0231/issue.md#L48"]
---

# [macOS] VS Code Find 父链超过键入解释器上限 · 调查与处置补记

原卡 `CUA-0231` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

键盘相关路径统一 40 父边并检查末节点，仍验证冲突、环和窗口

原件 `cua_issues:issues/CUA-0231/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

原窗口前台及 WPS 全挡后台都一次正确键入，Replace 与文件保持

原件 `cua_issues:issues/CUA-0231/issue.md#L40`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

原版 VS Code Find 首次普通键入误拒

五轮基准首次普通键入均 effect:none，独立粘贴才能得到词和匹配数。

VS Code 已前台，打开编辑器 Find / Replace，原空 Find 已聚焦。

早期证据缺少父链等字段；后续匹配实机证实解释器截于 32 条而原生上下文含 34 条有效父边。

原件 `cua_issues:issues/CUA-0231/issue.md#L48`。

[原记录 · \[macOS\] VS Code Find 父链超过键入解释器上限](I_20261121_cua-0231-vscode-find-depth.md) · [同月目录](INDEX.md)
