---
topics: ["target-binding", "input-routing", "window-observation"]
relations:
  follows: ["I_20261208_0002_cua-0402-d13-027-new-file-first-reference-retires"]
sources: ["cua_issues:issues/CUA-0402/issue.md#L42"]
---

# [macOS] VS Code 首次观察返回的 New File 引用在点击前失效 · 调查与处置补记

原卡 `CUA-0402` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

应用或平台约束。阶段为应用控件生存期。

旧 New File 引用已由系统 AX 返回 -25202。再次读取交付的是不同编号的新原生按钮，同窗点击后创建笔记，旧按钮没有收到输入。

Apple 对 -25202 的契约是原 AXUIElement 已失效。原回执和前后两棵树共同支持页面控件正常重建，原 SDK 拒绝保护了旧绑定。

原件 `cua_issues:issues/CUA-0402/issue.md#L42`。

[原记录 · \[macOS\] VS Code 首次观察返回的 New File 引用在点击前失效](I_20261208_0002_cua-0402-d13-027-new-file-first-reference-retires.md) · [同月目录](INDEX.md)
