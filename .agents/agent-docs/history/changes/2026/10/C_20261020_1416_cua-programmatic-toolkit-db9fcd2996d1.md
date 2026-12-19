---
topics: ["input-routing"]
sources: ["git:cua-programmatic-toolkit:db9fcd2996d1c4608c13d511caba858b4f1c392b"]
---

# [Linux] 前身 · [control] Harden Linux numeric editing and keyboard recipients

2026-10-20 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`tests`、`docs/api`、`docs/archive`、`skills`。

## [control] Harden Linux numeric editing and keyboard recipients

2026-10-20T14:16+08:00 · `db9fcd2996d1c4608c13d511caba858b4f1c392b`

Support guarded replacement for editable spin controls without a Text interface. Preserve insertion offsets after selected deletion, separate required receiver checks from optional discovery budgets, and avoid materializing defunct proxy event source…

源码或验证入口 `src/computer_use/native_semantics.py`、`tools/acceptance/v5-linux-compound-input.py`、`tools/acceptance/v5-linux-numeric-receiver.py`、`backends/linux/src/computer_use_linux/native.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/db9fcd2996d1c4608c13d511caba858b4f1c392b)

[同月目录](INDEX.md)
