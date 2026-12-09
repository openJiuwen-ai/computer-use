---
topics: ["foreground", "agent-integration"]
sources: ["git:cua-programmatic-toolkit:232406936ef91ad31bfe801c7b184751cd3a2dca", "git:cua-programmatic-toolkit:eba879ae71513214c0c90e061f8bffe5e6236702", "git:cua-programmatic-toolkit:87b3864abb0355d766105b04869a26b34058e610", "git:cua-programmatic-toolkit:cc8ce68d4748ff6219788e37e4d21c3a04989954"]
---

# 前身 · [agent] Keep delayed native activation inside the action restore scope 等 4 项

2026-09-27 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `docs`、`src/backends`、`src/tests`、`tools`、`skills`。

## [agent] Keep delayed native activation inside the action restore scope

2026-09-27T15:59+08:00 · `232406936ef91ad31bfe801c7b184751cd3a2dca`

源码或验证入口 `src/backends/macos/Sources/Driver.swift`、`src/tests/fixtures/InactiveMenuProbe.swift`、`src/backends/macos/Sources/ForegroundAssist.swift`、`docs/native-activation-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/232406936ef91ad31bfe801c7b184751cd3a2dca)

## [agent] Keep delayed callbacks inside the foreground restoration scope

2026-09-27T17:22+08:00 · `eba879ae71513214c0c90e061f8bffe5e6236702`

源码或验证入口 `src/tests/fixtures/InactiveMenuProbe.swift`、`src/backends/macos/Sources/ForegroundAssist.swift`、`tools/acceptance/test-inactive-menu.mjs`、`docs/native-activation-acceptance.zh-CN.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/eba879ae71513214c0c90e061f8bffe5e6236702)

## [agent] Report unconfirmed foreground transitions after cross-application actions

2026-09-27T19:55+08:00 · `87b3864abb0355d766105b04869a26b34058e610`

源码或验证入口 `src/tests/fixtures/CrossApplicationProbe.swift`、`src/backends/macos/Sources/ForegroundAssist.swift`、`skills/computer-use/SKILL.md`、`docs/computer-use-api.zh-CN.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/87b3864abb0355d766105b04869a26b34058e610)

## [agent] Restore foreground when a requested application launch activates itself

2026-09-27T20:48+08:00 · `cc8ce68d4748ff6219788e37e4d21c3a04989954`

源码或验证入口 `src/backends/macos/Sources/Driver.swift`、`src/tests/fixtures/LaunchActivationProbe.swift`、`src/backends/macos/Sources/ForegroundAssist.swift`、`skills/computer-use/SKILL.md` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/cc8ce68d4748ff6219788e37e4d21c3a04989954)

[同月目录](INDEX.md)
