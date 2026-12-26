---
topics: ["input-routing", "build-runtime", "verification", "window-observation", "foreground"]
sources: ["git:cua-programmatic-toolkit:d857e16c16097d785c0c4d906b978f5bb187afc3", "git:cua-programmatic-toolkit:2518044a05a19fd8c7f7bb6b0193a11e5ed945aa", "git:cua-programmatic-toolkit:b0505e9ce3c7e6a098f36cba51b90a9a722ed65f", "git:cua-programmatic-toolkit:156147b286cb4677e21448aec2a26923b4af4daa", "git:cua-programmatic-toolkit:2bd5bdf68533fc157270af8e0b604990b81f4cb3", "git:cua-programmatic-toolkit:7825d1bb05251d0ace19165def4a43f462a545bb", "git:cua-programmatic-toolkit:4910e3defff0ad0e49f1db06f54baef4022c6ffc"]
---

# 前身 · Merge final release-boundary adjacency fixtures into keyboard plan candidate 等 7 项

2026-11-01 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`tests/fixtures`、`tests`、`tests/sdk`。

## Merge final release-boundary adjacency fixtures into keyboard plan candidate

2026-11-01T10:09+08:00 · `d857e16c16097d785c0c4d906b978f5bb187afc3`

## Expect pointer preparation to stop at its unconfirmed release boundary

2026-11-01T10:21+08:00 · `2518044a05a19fd8c7f7bb6b0193a11e5ed945aa`

源码或验证入口 `src/backends/macos/Tests/Control/NativePointerSelectionPlanTests.swift`。

## experiment: omit process keyboard window override

2026-11-01T15:18+08:00 · `b0505e9ce3c7e6a098f36cba51b90a9a722ed65f`

源码或验证入口 `src/backends/macos/Sources/Control/BackgroundEvents.swift`。

## experiment: omit process keyboard window override

2026-11-01T15:20+08:00 · `156147b286cb4677e21448aec2a26923b4af4daa`

源码或验证入口 `src/backends/macos/Sources/Control/BackgroundEvents.swift`。

## Extract pointer focus contract selection without changing admission

2026-11-01T17:52+08:00 · `2bd5bdf68533fc157270af8e0b604990b81f4cb3`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`src/backends/macos/Sources/Control/InputContext/Passes/SampleNativeInputRoutes.swift`、`src/backends/macos/Tests/Control/NativePointerFocusTests.swift`。

## Separate Combo focus preparation from text replacement capability

2026-11-01T18:23+08:00 · `7825d1bb05251d0ace19165def4a43f462a545bb`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`tests/run_macos.py`、`tests/fixtures/native-combo-focus-preparation.json`、`tests/sdk/native/test_combo_focus_preparation_contract.py` 等。

## Extract pointer focus contract selection without changing admission

2026-11-01T18:24+08:00 · `4910e3defff0ad0e49f1db06f54baef4022c6ffc`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerFocusUnit.swift`、`src/backends/macos/Sources/Control/InputContext/Passes/SampleNativeInputRoutes.swift`、`src/backends/macos/Tests/Control/NativePointerFocusTests.swift`。

[同月目录](INDEX.md)
