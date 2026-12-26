---
topics: ["input-routing"]
relations:
  follows: ["I_20261017_cua-0004"]
sources: ["cua_issues:issues/CUA-0004/issue.md#L18", "cua_issues:issues/CUA-0004/issue.md#L24"]
---

# [macOS] 百度网盘搜索入口在元素输入准备时改变，新浮层编辑器需重读后重新指定 · 调查与处置补记

原卡 `CUA-0004` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 原子操作对照复核（2026-10-19）

原段落标明的日期。

D：原入口的一次输入没有对应对照。 Codex click入口→read新TextArea→click／全选／paste成功，不能代替对原入口的一次指定元素输入。项目分步恢复可用不消除原入口输入缺口，也不能由Codex的恢复推断项目独有失败。

本次只复核历史证据，没有新增实机操作或修改产品；项目复验、恢复能力、优先级与处置分别保留。

原件 `cua_issues:issues/CUA-0004/issue.md#L18`。

## 2026-10-19：按已验证公开恢复重评为P2，延期

原段落标明的日期。

B有界审阅后明确决定P2／deferred，resolution仍null，不记fixed或accepted_limitation。原失败、根因不确定性、冷态和构建边界均保留；改变的是影响分级与取舍，不是声称原故障消失。以下历史“无公开恢复／priority未定”描述只代表当时阶段。

独立A-v3在正式安装MCP的4af03184构建已有有限公开恢复，不用Codex代操作冒充项目通过；该证据也不当作当前319构建回归。模式shared、允许必要前台辅助；离散样本未见目标前台，不能证明无更短瞬态或所有后台情形。未知机理不自动构成P1；当前具体影响存在可发现、有限成本的项目路线。

百度入口需先显式click再read，观察可发现的新TextArea951，单次普通insert SYNC-A3-EDIT后双方AX／PNG真实完整；随后应用导航到searchNew，旧951清空在begin阶段effect none拒绝。后者是对实际上下文改变的预期stale保护，不能据此把原exec348准备阶段故障也定为正确或已修。当前页可见X清自有query后双方回首页空字段；没有Return或隐含提交。自动导航、准备阶段身份和后台绘制分别记录，不按应用名自动继任。

本卡延期范围为原入口一次typeText与编辑器继任的局部缺口。公开click→read新editor→input路线可用，不要求模型处理隐藏PID或焦点。仍未证明旧／新编辑器可安全自动接续，原one-call Codex等价对照也未完全成立，当前不改生产。

原件 `cua_issues:issues/CUA-0004/issue.md#L24`。

[原记录 · \[macOS\] 百度网盘搜索入口在元素输入准备时改变，新浮层编辑器需重读后重新指定](I_20261017_cua-0004.md) · [同月目录](INDEX.md)
