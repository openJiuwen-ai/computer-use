---
topics: ["action-receipts", "target-binding", "window-observation"]
relations:
  verifies: ["I_20261208_cua-0477"]
sources: ["cua_issues:issues/CUA-0477/verification.md"]
---

# [macOS] 生成路径选取同级非唯一 AXIdentifier，TCP 标签重放歧义 · 复验

CUA-0477 的复验。编目日期 2026-12-08 采用来源标明的日期。

发现日期 2026-12-08。批次 os-omni-macos-2026-12-08 和 os-omni-macos-2026-12-07。复验基于已含上游修正的 !72 v869fb761，实际加载的候选 f0214a0ca8576c420f8159d00e6566b76a238c3a。

同一原始抓包分别在两个全新的 Wireshark 进程与 SDK 会话中导出、重放。Conversations 与 Endpoints 共六个控件，普通及 fresh 均为 6/6，目标由各窗口单独读取。另一抓包改变计数后，四个稳定路径继续 4/4 双模式命中；两个 TCP 标签的旧名称均停止匹配，用现读名称 TCP · 2、TCP · 4 命中各自正确控件。

三次原始进程、抓包标识与六项逐项结果

来源 `cua_issues:issues/CUA-0477/verification.md`。

[复验对象 · \[macOS\] 生成路径选取同级非唯一 AXIdentifier，TCP 标签重放歧义](I_20261208_cua-0477.md) · [同月目录](INDEX.md)
