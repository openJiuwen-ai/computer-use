---
topics: ["project-evolution"]
relations:
  related: ["I_20261028_src-media-api-01-key-name-backspace"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-85", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-8"]
---

# [macOS] 批次复盘 · MEDIA-API-01：Backspace / BackSpace 命名门槛

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已验证解决（公共别名合同及Element/App实机）；Computer入口已做合同测试，尚无本轮实机全局输入验收。

状态依据 · 精确末token Backspace规范化为BackSpace，三公开入口均一次canonical请求/非法零请求。374b TextEdit Element使1234→123，App→12，旧拼写→1；历史模型误用保持。

余项 · Computer全局入口本轮未实机派发；不扩展为所有大小写别名或跨平台实机均已验收。

## 正式轮修复复核

改动 · Python client _key只将末token精确Backspace规范到BackSpace；三公开入口共用原验证

验证等级 · 实机原操作已验证

实测范围 · TextEdit1234：Element Backspace→123，App Backspace→12，旧拼写→1，均process；三入口单请求/非法零请求自动覆盖

未验范围 · Computer全局入口未实机执行，因实际桌面仍REAPER；不推广其它大小写别名

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-85`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-8`。

[相关 · MEDIA-API-01：Backspace / BackSpace 命名门槛](I_20261028_src-media-api-01-key-name-backspace.md) · [同月目录](INDEX.md)
