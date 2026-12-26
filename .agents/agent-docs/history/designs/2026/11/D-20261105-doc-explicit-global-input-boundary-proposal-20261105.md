---
topics: ["input-routing", "agent-integration"]
sources: ["cua-docs:explicit-global-input-boundary-proposal-20261105.zh-CN.md"]
---

# Agent 已决定对这个按钮执行全局鼠标点击。

设计或调查。日期 2026-11-05 采用来源标明的日期。

CU-004 全局输入由 Computer 直接输入方法显式承担的提案

2026-11-05 后续决定，以本条为当前实施要求： 用户在接受坐标基础提案后，要求 computer.xxx 全局输入像人手操作，不含多余的对象校验与选路。7a05ce1 的“仅 Computer 可触发全局”边界保留；本文原先让 Computer 复用完整对象准备、旧桌面接收者和原命中检查的部分已被修订。全局输入由系统按当前桌面／焦点路由，不要求先截图、AX、窗口目录、原对象仍被命中，不自动聚焦或归还；Target 保留为显式定位／坐标转换便利，其对象执行约束不再进入全局底座。当前源码尚有这些旧门槛，待按新提案 §2.1、§5.3、§6 清理。

原件 `cua-docs:explicit-global-input-boundary-proposal-20261105.zh-CN.md`。 内容摘要 `099020f728a1f0df`。

[同月目录](INDEX.md)
