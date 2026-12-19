---
topics: ["input-routing", "window-observation"]
relations:
  follows: ["I_20261018_cua-0005"]
sources: ["cua_issues:issues/CUA-0005/issue.md#L18", "cua_issues:issues/CUA-0005/issue.md#L24", "cua_issues:issues/CUA-0005/issue.md#L65"]
---

# [macOS] 普通 Chromium 搜索框输入后读回旧值，后续点击／清理期间出现新值，AX 与窗口像素不一致 · 调查与处置补记

原卡 `CUA-0005` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 原子操作对照复核（2026-10-19）

原段落标明的日期。

D：冷态插入、替换、清空三项均缺对应调用。 三项分别统计：指定元素普通插入、非空替换、空串替换。原exec411公开调用是Element.typeText('',replace=True)，不是独立App BackSpace；Codex额外click→Cmd+A→BackSpace是另一条清理路线。后续暖态项目恢复与双方后台截图旧画面均不补齐这三项对照，不标原操作通过。

本次只复核历史证据，没有新增实机操作或修改产品；项目复验、恢复能力、优先级与处置分别保留。

原件 `cua_issues:issues/CUA-0005/issue.md#L18`。

## 2026-10-19：按已验证公开恢复重评为P2，延期

原段落标明的日期。

B有界审阅后明确决定P2／deferred，resolution仍null，不记fixed或accepted_limitation。原失败、根因不确定性、冷态和构建边界均保留；改变的是影响分级与取舍，不是声称原故障消失。以下历史“无公开恢复／priority未定”描述只代表当时阶段。

独立A-v3在正式安装MCP的4af03184构建已有有限公开恢复，不用Codex代操作冒充项目通过；该证据也不当作当前319构建回归。模式shared、允许必要前台辅助；离散样本未见目标前台，不能证明无更短瞬态或所有后台情形。未知机理不自动构成P1；当前具体影响存在可发现、有限成本的项目路线。

哔哩哔哩A-v3 exec77/78已通过公开element.click准备→一次replace SYNC-A3-PUBLIC→read→clear，双方图树确认目标新值和最后空态。此前SYNCB-PUBLIC也有有限公开click→insert→clear记录；不把这些热态合成三轮冷启动。原exec411全选后BackSpace未消费仍是未修复事实，CUA6绘制说明不能解释或关闭它。

本卡延期范围为冷态后台直接输入／清空可靠性，真实消费／接收者根因仍unknown。公开正常点击准备后存在项目可行路线，不能继续以“基本搜索完全无项目恢复”作为P1依据；没有证据表明可删除接收者守卫、自动Raise或重复正文。CUA9修复不被推定为同根或本卡已修。

原件 `cua_issues:issues/CUA-0005/issue.md#L24`。

## 状态历史与证据

按原卡更新日编目，段落未给出独立日期。

2026-10-18：A 新发现，根因unknown、priority待B分诊。与 CUA-0001 相邻回归关联；与 CUA-0004 的图树差异相似，尚未证明同机制，暂不合并。B 接收现场进行观察对照。未修改生产源码或构建。

原件 `cua_issues:issues/CUA-0005/issue.md#L65`。

[原记录 · \[macOS\] 普通 Chromium 搜索框输入后读回旧值，后续点击／清理期间出现新值，AX 与窗口像素不…](I_20261018_cua-0005.md) · [同月目录](INDEX.md)
