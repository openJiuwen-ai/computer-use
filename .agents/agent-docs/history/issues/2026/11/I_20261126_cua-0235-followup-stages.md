---
topics: ["project-evolution"]
relations:
  follows: ["I_20261121_cua-0235-webkit-rich-full-range"]
sources: ["cua_issues:issues/CUA-0235/issue.md#L36", "cua_issues:issues/CUA-0235/issue.md#L40", "cua_issues:issues/CUA-0235/issue.md#L48", "cua_issues:issues/CUA-0235/issue.md#L80"]
---

# [macOS] WebKit 富文本全文替换需要实际完整选区 · 调查与处置补记

原卡 `CUA-0235` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

证明首末原叶、同窗、完整字面量与长度后设置并复核一个完整数值选区，再走原定向键入。单叶沿用已验证范围编辑。

原件 `cua_issues:issues/CUA-0235/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

当前父驱动一次写入你好🙂，beforeinput 从完整 BODY: 开始，input 后只保留新字，约 712 ms，桌面与相邻网页通过

原件 `cua_issues:issues/CUA-0235/issue.md#L40`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

定向全选后实际选择仍折叠导致 WebKit 全文替换变前插

已派发 replace=True 实际产生 你好🙂BODY:。

原后台 WebKit 编辑正文，Command+A 已收但实际选区仍空。

派发快捷键不能确认实际全文选区。多文本叶本身无法复现。失败准备后的不利双叶是受控复现。

原件 `cua_issues:issues/CUA-0235/issue.md#L48`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

WebKit 全文替换已派发却保留原正文

replace=True 回执为已派发，期望 你好🙂，回读 你好🙂BODY:。

从完整原始正文直接执行一次元素级 type_text(replace=True)。

轨迹尚无法区分选区建立、保持或编辑器收件。

原件 `cua_issues:issues/CUA-0235/issue.md#L80`。

[原记录 · \[macOS\] WebKit 富文本全文替换需要实际完整选区](I_20261121_cua-0235-webkit-rich-full-range.md) · [同月目录](INDEX.md)
