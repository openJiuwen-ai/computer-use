---
topics: ["window-observation", "documentation"]
sources: ["git:cua-programmatic-toolkit:bc36c0ce2f7d0f082abcfd631cd628f32e08beb3", "git:cua-programmatic-toolkit:a790773b27048fcf3926329bd25cb5a82a4413c2"]
---

# [Windows] 前身 · [read] [control] Fix Windows Start search and native UIA traversal 等 2 项

2026-10-14 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `backends`、`src/computer_use`、`tests`、`tools`、`docs/design`。

## [read] [control] Fix Windows Start search and native UIA traversal

2026-10-14T17:21+08:00 · `bc36c0ce2f7d0f082abcfd631cd628f32e08beb3`

Read hosted cross-process content through native UIA and retain the same COM objects for actions. Prove scope through the UIA parent chain, prioritize structural reads before expensive text, and preserve legacy HWND text through an identity-checked r…
Support a standalone Windows key and keep an explicitly editable receiver when the driver cannot bind internal actuators. Update the system interop build, regressions, platform Skill and support documentation.

源码或验证入口 `backends/windows/Native.cs`、`backends/windows/NativeRead.cs`、`backends/windows/NativeStore.cs`、`backends/windows/NativeTextUia.cs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/bc36c0ce2f7d0f082abcfd631cd628f32e08beb3)

## [docs] Update Windows handoff for committed fixes

2026-10-14T17:22+08:00 · `a790773b27048fcf3926329bd25cb5a82a4413c2`

源码或验证入口 `docs/guides/windows-development-handoff.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a790773b27048fcf3926329bd25cb5a82a4413c2)

[同月目录](INDEX.md)
