---
topics: ["input-routing"]
relations:
  follows: ["I_20261022_cua-0021"]
sources: ["cua_issues:issues/CUA-0021/issue.md#L63"]
---

# [macOS] VS Code新独立窗口仍报告旧工作区输入，App快捷键和元素输入准备失败 · 调查与处置补记

原卡 `CUA-0021` 中的调查与处置，按各段落注明的日期依据编入 2026-10-23。

## 2026-10-23 Codex配对补测（仅记录）

原段落标明的日期。

P002重新创建自有Welcome实例399／根3，P003仍报输入在实例外；P005新App Cmd+N在应用激活准备阶段拒绝，effect possible。Codex首次getApp选中旧pipeline工作区，未向它发送测试正文。通过Window菜单选Welcome后C007的Cmd+N创建Untitled-1；P014后验确认新标签和editor，背景旧图单列。

Codex macOS公开getApp只支持应用名／bundle ID／路径，windowId绑定仅文档支持Linux／Windows。选择菜单已改变必要初态，因此C007只算恢复，冷态新窗口App快捷键和冷态指定editor替换两项仍无法表达严格对应目标；不能记Codex正常。后续已准备空editor的替换另见CUA-0022。测试自有新窗已关闭，两个原工作区保留；无实现修改。

本节更新旧文中对照缺失的当前判定，不覆盖历史版本证据；状态仍为diagnosing。详见配对补测总报告，本次原件索引为evidence/codex-pairs-20261023.json。

原件 `cua_issues:issues/CUA-0021/issue.md#L63`。

[原记录 · \[macOS\] VS Code新独立窗口仍报告旧工作区输入，App快捷键和元素输入准备失败](I_20261022_cua-0021.md) · [同月目录](INDEX.md)
