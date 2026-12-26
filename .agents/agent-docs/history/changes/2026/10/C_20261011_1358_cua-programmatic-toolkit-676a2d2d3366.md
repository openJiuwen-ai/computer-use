---
topics: ["target-binding", "foreground", "verification", "input-routing"]
sources: ["git:cua-programmatic-toolkit:676a2d2d3366831727e1bca80556f910765bc53f", "git:cua-programmatic-toolkit:882dcff991f677f9c1609fcbdf967f98596a1a07", "git:cua-programmatic-toolkit:4b1017223638d0101db3b59db04c5e7598028abc", "git:cua-programmatic-toolkit:d4063986d0be4de62400acd623b7c655fe64e5cb", "git:cua-programmatic-toolkit:42d9877f23f69bcd792bd4c51a980bb93d58c959"]
---

# [Linux] 前身 · [control] record Linux receiver acceptance gaps and focus race 等 5 项

2026-10-11 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/status`、`python`、`docs/design`、`docs/proposals`。

## [control] record Linux receiver acceptance gaps and focus race

2026-10-11T13:58+08:00 · `676a2d2d3366831727e1bca80556f910765bc53f`

源码或验证入口 `python/tests/test_linux_native_keyboard.py`、`docs/status/known-issues.md`、`docs/status/linux-backend.md`、`docs/status/v5-implementation.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/676a2d2d3366831727e1bca80556f910765bc53f)

## [control] pin receiver SDD to reproducible regression baseline

2026-10-11T14:00+08:00 · `882dcff991f677f9c1609fcbdf967f98596a1a07`

源码或验证入口 `docs/status/linux-backend.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/882dcff991f677f9c1609fcbdf967f98596a1a07)

## [control] Preserve keyboard receivers during continuous input

2026-10-11T20:43+08:00 · `4b1017223638d0101db3b59db04c5e7598028abc`

源码或验证入口 `tools/acceptance/v5-linux-receiver.py`、`python/tests/test_linux_native_keyboard.py`、`tools/acceptance/v5-app-typing-continuity.py`、`src/backends/linux/tests/v5_receiver_fixture.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4b1017223638d0101db3b59db04c5e7598028abc)

## [control] Document receiver lifetime and verified input boundaries

2026-10-11T20:44+08:00 · `d4063986d0be4de62400acd623b7c655fe64e5cb`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d4063986d0be4de62400acd623b7c655fe64e5cb)

## [control] Resolve Linux pointer hits through retained control parts

2026-10-11T21:26+08:00 · `42d9877f23f69bcd792bd4c51a980bb93d58c959`

源码或验证入口 `tools/acceptance/v5-linux-control-parts.py`、`python/tests/test_linux_native_selection.py`、`python/tests/test_linux_native_element_pointer.py`、`src/backends/linux/src/computer_use_linux/native.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/42d9877f23f69bcd792bd4c51a980bb93d58c959)

[同月目录](INDEX.md)
