---
topics: ["input-routing", "agent-integration", "foreground", "window-observation"]
sources: ["git:cua-programmatic-toolkit:0af43d32ff215562eaf1626cd483e70bc0df7df0", "git:cua-programmatic-toolkit:cd04ee7253a4a0ef321b9c9be84835d3b92a49bd", "git:cua-programmatic-toolkit:7839f7e6fff891dfe57695fe414859607c75ceda", "git:cua-programmatic-toolkit:1af07be7c0076f6506c5afc980e1feb960fc7fda", "git:cua-programmatic-toolkit:e7532f57e6e71e6148e30abd689ce5a4cfea0c80", "git:cua-programmatic-toolkit:3aed87207dc003430fa4317d35a4f03804940f5e", "git:cua-programmatic-toolkit:4d5ec867b6a2007b6e8850432f9585148757affa"]
---

# 前身 · [agent] Scroll whole pages through native scrollbar controls 等 7 项

2026-09-26 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs`、`src/backends`、`src/tests`、`skills`、`src/scripts`。

## [agent] Scroll whole pages through native scrollbar controls

2026-09-26T14:33+08:00 · `0af43d32ff215562eaf1626cd483e70bc0df7df0`

源码或验证入口 `src/tests/desktop-scroll.ts`、`src/tests/fixtures/ScrollProbe.swift`、`src/backends/macos/Sources/Driver.swift`、`src/backends/macos/Sources/ApplicationAccess.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/0af43d32ff215562eaf1626cd483e70bc0df7df0)

## [agent] Trace native drag tracking separately from event delivery

2026-09-26T14:54+08:00 · `cd04ee7253a4a0ef321b9c9be84835d3b92a49bd`

源码或验证入口 `src/tests/desktop-drag.ts`、`src/tests/fixtures/DragProbe.swift`、`docs/native-drag-diagnostics.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cd04ee7253a4a0ef321b9c9be84835d3b92a49bd)

## [agent] Avoid caching explicitly unfocused keyboard recipients

2026-09-26T15:13+08:00 · `7839f7e6fff891dfe57695fe414859607c75ceda`

源码或验证入口 `src/tests/desktop-focus-conflict.ts`、`src/tests/fixtures/FocusConflictProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`docs/input-focus-conflict-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7839f7e6fff891dfe57695fe414859607c75ceda)

## [agent] Route selectable menu item keys through their input container

2026-09-26T16:24+08:00 · `1af07be7c0076f6506c5afc980e1feb960fc7fda`

源码或验证入口 `src/tests/desktop-menu-input.ts`、`src/backends/macos/Sources/ApplicationAccess.swift`、`src/tests/fixtures/SelectionContainerKeyboardProbe.swift`、`skills/computer-use/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/1af07be7c0076f6506c5afc980e1feb960fc7fda)

## [agent] Align scroll recovery guidance with desktop capabilities

2026-09-26T17:04+08:00 · `e7532f57e6e71e6148e30abd689ce5a4cfea0c80`

源码或验证入口 `src/backends/macos/Sources/ApplicationAccess.swift`、`docs/text-delivery-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/e7532f57e6e71e6148e30abd689ce5a4cfea0c80)

## [agent] Place an explicit caret when clicking an empty text area

2026-09-26T17:49+08:00 · `3aed87207dc003430fa4317d35a4f03804940f5e`

源码或验证入口 `src/tests/desktop-empty-text-click.ts`、`src/tests/fixtures/EmptyParagraphProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift`、`package.json` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/3aed87207dc003430fa4317d35a4f03804940f5e)

## [agent] Separate native full-value replacement from keyboard readiness

2026-09-26T19:58+08:00 · `4d5ec867b6a2007b6e8850432f9585148757affa`

源码或验证入口 `src/tests/desktop-focus-preparation.ts`、`src/backends/macos/Sources/Driver.swift`、`src/tests/fixtures/FocusPreparationProbe.swift`、`src/backends/macos/Sources/ApplicationAccess.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/4d5ec867b6a2007b6e8850432f9585148757affa)

[同月目录](INDEX.md)
