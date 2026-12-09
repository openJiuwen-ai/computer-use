---
topics: ["window-observation", "verification"]
sources: ["git:cua-programmatic-toolkit:6bb71cd9bc85dccccbd8e9e24d5d254bc62c7077", "git:cua-programmatic-toolkit:7a3a4f7dc786a90ddf02bbe00546bad26ca418ca", "git:cua-programmatic-toolkit:47e0929beae0a441efe7d09ebaf7b8049d58608b", "git:cua-programmatic-toolkit:d770f42302e265258b0c791b82b1aa50baa94362", "git:cua-programmatic-toolkit:7c38c223909e1ee731a536fca17a4c3deca78ae1", "git:cua-programmatic-toolkit:b171bfb06d174ff2591c1c0292d91c56e0feddef", "git:cua-programmatic-toolkit:8f685fc4167158730f7efbab77f99a57d0a17faa"]
---

# 前身 · [read] Document v5 defaults and cross-platform acceptance boundaries 等 7 项

2026-10-12 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/design`、`docs/status`、`python`、`tests/fixtures`。

## [read] Document v5 defaults and cross-platform acceptance boundaries

2026-10-12T08:19+08:00 · `6bb71cd9bc85dccccbd8e9e24d5d254bc62c7077`

源码或验证入口 `README.md`、`src/README.md`、`docs/README.md`、`docs/api/protocol.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/6bb71cd9bc85dccccbd8e9e24d5d254bc62c7077)

## [read] Document current v5 entry and test-only legacy adapter

2026-10-12T08:40+08:00 · `7a3a4f7dc786a90ddf02bbe00546bad26ca418ca`

源码或验证入口 `README.md`、`docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`、`docs/proposals/v5-execution-backend.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7a3a4f7dc786a90ddf02bbe00546bad26ca418ca)

## [control] Retain application and window scope before observing content

2026-10-12T09:04+08:00 · `47e0929beae0a441efe7d09ebaf7b8049d58608b`

源码或验证入口 `python/tests/test_content_pages.py`、`python/tests/test_native_client.py`、`tools/acceptance/v5-native-launch.py`、`python/src/computer_use/client/native.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/47e0929beae0a441efe7d09ebaf7b8049d58608b)

## [read] Record GIMP task and scope-retention verification

2026-10-12T09:08+08:00 · `d770f42302e265258b0c791b82b1aa50baa94362`

源码或验证入口 `docs/status/v5-implementation.zh-CN.md`、`docs/design/execution-backend-sdd.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/d770f42302e265258b0c791b82b1aa50baa94362)

## [read] Document the single Linux v5 execution path and acceptance

2026-10-12T10:41+08:00 · `7c38c223909e1ee731a536fca17a4c3deca78ae1`

源码或验证入口 `docs/guides/linux.md`、`docs/status/README.md`、`docs/status/support.md`、`docs/status/linux-backend.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7c38c223909e1ee731a536fca17a4c3deca78ae1)

## [read] Document macOS native helper ownership and acceptance

2026-10-12T11:19+08:00 · `b171bfb06d174ff2591c1c0292d91c56e0feddef`

Describe the v5 helper boundaries and immutable native checks, point historical links to archived sources, and record the frozen-source test, packaging and public background-input evidence.

源码或验证入口 `docs/design/read.md`、`docs/design/README.md`、`docs/design/control.md`、`docs/design/native-ownership.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/b171bfb06d174ff2591c1c0292d91c56e0feddef)

## [control] Retire the Windows legacy execution strategy

2026-10-12T11:35+08:00 · `8f685fc4167158730f7efbab77f99a57d0a17faa`

Keep a single protocol 5 session, separate UIA composition from dispatch, and archive the old Backend renderer, lookup, input routing and observation caches.
Validate production dispatch over real stdio with portable providers, cancellation and EOF cleanup. Full regression: 1385 tests; official net48/C#5 compilation and wheel manifest checks pass. Windows GUI acceptance remains pending.

源码或验证入口 `src/backends/windows/Wire.cs`、`src/backends/windows/Input.cs`、`src/backends/windows/Driver.cs`、`src/backends/windows/Program.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/8f685fc4167158730f7efbab77f99a57d0a17faa)

[同月目录](INDEX.md)
