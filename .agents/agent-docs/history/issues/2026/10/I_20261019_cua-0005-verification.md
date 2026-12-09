---
topics: ["input-routing", "window-observation"]
relations:
  verifies: ["I_20261018_cua-0005"]
sources: ["cua_issues:issues/CUA-0005/verification.md"]
---

# [macOS] 普通 Chromium 搜索框输入后读回旧值，后续点击／清理期间出现新值，AX 与窗口像素不一致 · 复验

CUA-0005 的复验。编目日期 2026-10-19 采用来源登记日期。

B有界审阅后明确决定P2／deferred，resolution仍null，不记fixed或accepted_limitation。原失败、根因不确定性、冷态和构建边界均保留；改变的是影响分级与取舍，不是声称原故障消失。以下历史“无公开恢复／priority未定”描述只代表当时阶段。

独立A-v3在正式安装MCP的4af03184构建已有有限公开恢复，不用Codex代操作冒充项目通过；该证据也不当作当前319构建回归。模式shared、允许必要前台辅助；离散样本未见目标前台，不能证明无更短瞬态或所有后台情形。未知机理不自动构成P1；当前具体影响存在可发现、有限成本的项目路线。

哔哩哔哩A-v3 exec77/78已通过公开element.click准备→一次replace SYNC-A3-PUBLIC→read→clear，双方图树确认目标新值和最后空态。此前SYNCB-PUBLIC也有有限公开click→insert→clear记录；不把这些热态合成三轮冷启动。原exec411全选后BackSpace未消费仍是未修复事实，CUA6绘制说明不能解释或关闭它。

来源 `cua_issues:issues/CUA-0005/verification.md`。

[复验对象 · \[macOS\] 普通 Chromium 搜索框输入后读回旧值，后续点击／清理期间出现新值，AX 与窗口像素不…](I_20261018_cua-0005.md) · [同月目录](INDEX.md)
