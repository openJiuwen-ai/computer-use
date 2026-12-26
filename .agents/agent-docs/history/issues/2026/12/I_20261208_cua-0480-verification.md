---
topics: ["action-receipts", "target-binding"]
relations:
  verifies: ["I_20261208_cua-0480"]
sources: ["cua_issues:issues/CUA-0480/verification.md"]
---

# [macOS] 显式绑定可把 TextEdit 经验方法接到 VSCodium，回执仍标 TextEdit · 复验

CUA-0480 的复验。编目日期 2026-12-08 采用来源标明的日期。

发现日期 2026-12-08，批次 os-omni-macos-2026-12-07。固定版本 f0214a0ca8576c420f8159d00e6566b76a238c3a，在隔离 macOS 15.2 客体运行。

分别将已发布的 TextEdit 方法通过 from_app 与显式类型绑定到 VSCodium。两次都在写入前报告实际所有者与接收者，另一份同名文件保持原内容。随后 VSCodium 自己保存时写入了此前的脏标记。正确绑定 TextEdit 时，独立读取其文件得到 seed-TextEdit-SAVED。

实窗结果、实际驱动和独立文件回读

来源 `cua_issues:issues/CUA-0480/verification.md`。

[复验对象 · \[macOS\] 显式绑定可把 TextEdit 经验方法接到 VSCodium，回执仍标 TextEdit](I_20261208_cua-0480.md) · [同月目录](INDEX.md)
