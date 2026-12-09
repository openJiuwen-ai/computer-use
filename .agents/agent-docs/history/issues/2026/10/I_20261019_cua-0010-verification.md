---
topics: ["input-routing", "window-observation"]
relations:
  verifies: ["I_20261018_cua-0010"]
sources: ["cua_issues:issues/CUA-0010/verification.md"]
---

# [macOS] QQ音乐已观察搜索框缺少元素输入与点击准备路线 · 复验

CUA-0010 的复验。编目日期 2026-10-19 采用来源登记日期。

当前状态：diagnosing，P1候选；未修复、未关闭。A本轮用正式安装MCP和独立Codex CUA实机，driver4af0318…/Python858f64…，没有切换驱动或用SDK runner冒充MCP。证据保留原失败；本文件不是B修复验收。

冷读及排行导航01–05 · 空搜索可见，Element275.click实际进入排行 · Codex03/10同页面 · 观察／该导航可用；首截图/刷新树时序单列

指定元素插入06/08 · 普通ASCII在Python receiver层被拒，none/no正文派发；子树只显示search代理 · Codex10仍空，11click→12建议下拉，13普通输入→14 PNG完整自有query；项目15 PNG相符 · 存在用户级输入能力；项目指定元素路线未达到效果

来源 `cua_issues:issues/CUA-0010/verification.md`。

[复验对象 · \[macOS\] QQ音乐已观察搜索框缺少元素输入与点击准备路线](I_20261018_cua-0010.md) · [同月目录](INDEX.md)
