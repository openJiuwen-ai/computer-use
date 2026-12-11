---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0388/issue.md"]
---

# [macOS] Wireshark 过滤后公开 AX 观察缺报文列表行

原问题号 `CUA-0388`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D13-057。

## 现象与触发条件

在原 Wireshark 主窗正确应用捕获与显示过滤器后，读取 GET 请求和 200 响应所在报文行。

SDK 文本未列出报文行。截图读到请求和响应，并从隔离抓包文件独立核对，因此任务仍通过。

attempt-007 归档结果通过，入口 public_sdk_scripted，驱动 SHA-256 d7b8f77df05698af296e8ecfd47b1af78c0902ddd5006bb7a20e5c3fc651ddb4，全局许可 false。 原轮控制记录


## 原记录的归因与证据

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为观察采集。 优先级待证。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0388/issue.md`。

[同月目录](INDEX.md)
