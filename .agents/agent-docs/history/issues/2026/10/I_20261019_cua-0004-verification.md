---
topics: ["input-routing"]
relations:
  verifies: ["I_20261017_cua-0004"]
sources: ["cua_issues:issues/CUA-0004/verification.md"]
---

# [macOS] 百度网盘搜索入口在元素输入准备时改变，新浮层编辑器需重读后重新指定 · 复验

CUA-0004 的复验。编目日期 2026-10-19 采用来源登记日期。

B有界审阅后明确决定P2／deferred，resolution仍null，不记fixed或accepted_limitation。原失败、根因不确定性、冷态和构建边界均保留；改变的是影响分级与取舍，不是声称原故障消失。以下历史“无公开恢复／priority未定”描述只代表当时阶段。

独立A-v3在正式安装MCP的4af03184构建已有有限公开恢复，不用Codex代操作冒充项目通过；该证据也不当作当前319构建回归。模式shared、允许必要前台辅助；离散样本未见目标前台，不能证明无更短瞬态或所有后台情形。未知机理不自动构成P1；当前具体影响存在可发现、有限成本的项目路线。

百度入口需先显式click再read，观察可发现的新TextArea951，单次普通insert SYNC-A3-EDIT后双方AX／PNG真实完整；随后应用导航到searchNew，旧951清空在begin阶段effect none拒绝。后者是对实际上下文改变的预期stale保护，不能据此把原exec348准备阶段故障也定为正确或已修。当前页可见X清自有query后双方回首页空字段；没有Return或隐含提交。自动导航、准备阶段身份和后台绘制分别记录，不按应用名自动继任。

来源 `cua_issues:issues/CUA-0004/verification.md`。

[复验对象 · \[macOS\] 百度网盘搜索入口在元素输入准备时改变，新浮层编辑器需重读后重新指定](I_20261017_cua-0004.md) · [同月目录](INDEX.md)
