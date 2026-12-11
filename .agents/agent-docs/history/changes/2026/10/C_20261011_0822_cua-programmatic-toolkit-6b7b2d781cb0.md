---
topics: ["window-observation", "verification", "architecture", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:6b7b2d781cb0342ad0e68b2a3c0163f122b6243f", "git:cua-programmatic-toolkit:d2919749416c47a12509d4e4a93e7404e3c9a67f", "git:cua-programmatic-toolkit:8ec3a02fc931e80e5334e6a1ff2ab82409c60e30", "git:cua-programmatic-toolkit:12e4e98bd5799813e23b1d6f40d2f557455e84ac", "git:cua-programmatic-toolkit:becaf439bd9a0ecd425c0014420b0eb1f7104c36", "git:cua-programmatic-toolkit:25f67fc68aa7b511c506d0a39d7a1737c44b2621", "git:cua-programmatic-toolkit:1786aad9e4668d2fa3216213c291936bc7d7a788"]
---

# 前身 · [read] add independent Linux v5 window and desktop capture 等 7 项

2026-10-11 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `python`、`src/backends`、`docs/status`、`tests/fixtures`、`tools`。

## [read] add independent Linux v5 window and desktop capture

2026-10-11T08:22+08:00 · `6b7b2d781cb0342ad0e68b2a3c0163f122b6243f`

源码或验证入口 `python/tests/test_native_desktop.py`、`tools/acceptance/v5-linux-capture.py`、`python/tests/test_linux_native_capture.py`、`python/src/computer_use/client/connection.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6b7b2d781cb0342ad0e68b2a3c0163f122b6243f)

## [read] document Linux v5 capture contracts and native verification

2026-10-11T08:25+08:00 · `d2919749416c47a12509d4e4a93e7404e3c9a67f`

源码或验证入口 `docs/status/linux-backend.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d2919749416c47a12509d4e4a93e7404e3c9a67f)

## [control][read] consolidate v5 design and executable implementation SDD

2026-10-11T09:58+08:00 · `8ec3a02fc931e80e5334e6a1ff2ab82409c60e30`

源码或验证入口 `docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8ec3a02fc931e80e5334e6a1ff2ab82409c60e30)

## [read] retain X11 capture storage and expose unconfirmed redraws

2026-10-11T11:43+08:00 · `12e4e98bd5799813e23b1d6f40d2f557455e84ac`

源码或验证入口 `src/client/images.ts`、`src/client/results.ts`、`src/protocol/captures.ts`、`src/observation/image-caption.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/12e4e98bd5799813e23b1d6f40d2f557455e84ac)

## [read] document persistent capture lifecycle and GUI acceptance

2026-10-11T11:45+08:00 · `becaf439bd9a0ecd425c0014420b0eb1f7104c36`

源码或验证入口 `docs/status/known-issues.md`、`docs/status/linux-backend.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/becaf439bd9a0ecd425c0014420b0eb1f7104c36)

## [read] distinguish empty X11 window directories from missing catalogues

2026-10-11T13:19+08:00 · `25f67fc68aa7b511c506d0a39d7a1737c44b2621`

源码或验证入口 `python/tests/test_linux_window_catalogue.py`、`src/backends/linux/src/computer_use_linux/x11.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/25f67fc68aa7b511c506d0a39d7a1737c44b2621)

## [control] bind Linux desktop keys to observed native windows

2026-10-11T14:39+08:00 · `1786aad9e4668d2fa3216213c291936bc7d7a788`

源码或验证入口 `tools/acceptance/v5-linux-desktop-key.py`、`python/tests/test_linux_native_pointer.py`、`python/tests/test_linux_native_desktop_key.py`、`src/backends/linux/tests/v5_desktop_key_fixture.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1786aad9e4668d2fa3216213c291936bc7d7a788)

[同月目录](INDEX.md)
