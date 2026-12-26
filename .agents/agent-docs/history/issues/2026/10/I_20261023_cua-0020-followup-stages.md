---
topics: ["target-binding", "input-routing"]
relations:
  follows: ["I_20261022_cua-0020"]
sources: ["cua_issues:issues/CUA-0020/issue.md#L40"]
---

# [macOS] 即时查询到的浏览器链接在点击 begin 被窗口身份上下文拒绝 · 调查与处置补记

原卡 `CUA-0020` 中的调查与处置，按各段落注明的日期依据编入 2026-10-23。

## 2026-10-23 Codex配对补测（仅记录）

原段落标明的日期。

同一Chrome独立测试标签、同一搜索URL，在about:blank→搜索结果重新导航后配对。项目P095即时查询“计算机科学”链接后直接click，中间无App整窗read；Codex C105对当次同链接单次click，双方均打开文章，前台由P094／P097确认Chrome。C099／C106独立后验及URL核对，专用标签已关闭。

这是当前重新导航条件的对应成功；本轮更早P092曾整窗读过搜索页，绑定历史并未全部消除。旧R011精确保存的窗口事实、时序及初始前台未冻结，原expected role=AXWindow瞬时错误未复现，不写fixed，也不把本轮成功回填成旧版严格冷态通过。

本节更新旧文中对照缺失的当前判定，不覆盖历史版本证据；状态仍为diagnosing。详见配对补测总报告，本次原件索引为evidence/codex-pairs-20261023.json。

原件 `cua_issues:issues/CUA-0020/issue.md#L40`。

[原记录 · \[macOS\] 即时查询到的浏览器链接在点击 begin 被窗口身份上下文拒绝](I_20261022_cua-0020.md) · [同月目录](INDEX.md)
