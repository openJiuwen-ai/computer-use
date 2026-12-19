---
topics: ["build-runtime"]
sources: ["git:cua-programmatic-toolkit:92c3753a259d9e696d204a059ad22caffb7beb5f", "git:cua-programmatic-toolkit:3be55626d5b1d721123fd0768d66fa683801d5c4", "git:cua-programmatic-toolkit:4188c829f0d5f25d19b13e24dd8101276ad647f7", "git:cua-programmatic-toolkit:945de9114faf548b866898056c41d9c2a5159a17", "git:cua-programmatic-toolkit:ae81afcf2b4b98ccccc6de65da4d614b7544605a"]
---

# [macOS] 前身 · [control] Add file-panel confirmation comparisons and release evidence 等 5 项

2026-10-16 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs/status`、`tools`、`docs/archive`、`docs/guides`、`tests/fixtures`。

## [control] Add file-panel confirmation comparisons and release evidence

2026-10-16T01:25+08:00 · `92c3753a259d9e696d204a059ad22caffb7beb5f`

Verify the observed Go To field before typing and separate native Confirm from App or Element Return. Record the successful direct and addressed-submit flows, the failed Confirm plus App Return flow, and withdrawn routing experiments.
Record native screenshot delivery acceptance, independent Python 3.12 wheel/MCP checks, the incomplete Numbers task, and the remaining long-text deadline regression. GA gates remain open.

源码或验证入口 `tools/acceptance/v5-nested-modal.py`、`docs/status/known-issues.md`、`docs/guides/acceptance-tools.md`、`docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/92c3753a259d9e696d204a059ad22caffb7beb5f)

## [control] Add ungranted macOS permission host acceptance

2026-10-16T05:08+08:00 · `3be55626d5b1d721123fd0768d66fa683801d5c4`

源码或验证入口 `tools/acceptance/v5-permission-host.py`、`tests/fixtures/PermissionHostProbe.swift`、`docs/guides/acceptance-tools.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3be55626d5b1d721123fd0768d66fa683801d5c4)

## [control] Document macOS release checks and Numbers input limitation

2026-10-16T05:08+08:00 · `4188c829f0d5f25d19b13e24dd8101276ad647f7`

源码或验证入口 `docs/status/known-issues.md`、`docs/status/macos-ga-readiness.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4188c829f0d5f25d19b13e24dd8101276ad647f7)

## [control] Verify current clean installation and scalar input lifecycle

2026-10-16T13:49+08:00 · `945de9114faf548b866898056c41d9c2a5159a17`

源码或验证入口 `docs/status/macos-ga-readiness.zh-CN.md`、`docs/archive/acceptance/2026-10/release/clean-install-20261016.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/945de9114faf548b866898056c41d9c2a5159a17)

## [control] Record input timing limits and fingerprint acceptance builds

2026-10-16T14:40+08:00 · `ae81afcf2b4b98ccccc6de65da4d614b7544605a`

源码或验证入口 `tools/acceptance/v5-selected-text.py`、`docs/status/known-issues.md`、`docs/archive/acceptance/2026-10/README.md`、`docs/archive/acceptance/2026-10/control/text-input-throughput-20261016.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/ae81afcf2b4b98ccccc6de65da4d614b7544605a)

[同月目录](INDEX.md)
