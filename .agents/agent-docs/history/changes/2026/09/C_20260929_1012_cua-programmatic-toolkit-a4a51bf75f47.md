---
topics: ["project-evolution"]
sources: ["git:cua-programmatic-toolkit:a4a51bf75f4771447fedfb67d930d1c29320446a", "git:cua-programmatic-toolkit:94bfe478bb2bf760ce7581e9ba3f5647f8d2e66f"]
---

# 前身 · [control] Prefer native replacement and separate completion from input readiness 等 2 项

2026-09-29 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `tests/desktop`、`docs/status`、`tests/fixtures`、`docs/proposals`、`docs/research`。

## [control] Prefer native replacement and separate completion from input readiness

2026-09-29T10:12+08:00 · `a4a51bf75f4771447fedfb67d930d1c29320446a`

Share result verification between native replacement and ordinary input. Prioritize AXSelectedText only in the existing native-control scope; preserve AXValue fallback and prevent replay after uncertain writes.
Validation: build; native capability boundaries; 373 SDK tests; five native scenarios repeated 20 times in shared mode. Full-run desktop sampling observed unrelated/unattributed changes; the separate five-case run preserved all sampled desktop state.…

源码或验证入口 `src/backends/macos/Sources/Control/ElementText.swift`、`tests/fixtures/ReliabilityInputProbe.swift`、`tests/desktop/test-native-text-reliability.mjs`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/a4a51bf75f4771447fedfb67d930d1c29320446a)

## [control] Validate native editing and input cleanup against real apps

2026-09-29T11:33+08:00 · `94bfe478bb2bf760ce7581e9ba3f5647f8d2e66f`

Record the four-MVP implementation, upstream mechanisms and same-state CUA/Peekaboo comparisons. Separate content completion from later input readiness in the Skill, and keep cancellation coverage on an actual keyboard route after native editing beco…
Validation covers 280 repeated text chains, 100 controlled drag interruptions, 38 element checks, WebKit, background VS Code Quick Open and reviewed ReAct tasks in native forms, LibreOffice, Mail and Terminal.

源码或验证入口 `tests/desktop/desktop-drag.ts`、`tests/desktop/desktop-web-input.ts`、`tests/desktop/desktop-foreground-assist.ts`、`tests/fixtures/ForegroundAssistProbe.swift` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/94bfe478bb2bf760ce7581e9ba3f5647f8d2e66f)

[同月目录](INDEX.md)
