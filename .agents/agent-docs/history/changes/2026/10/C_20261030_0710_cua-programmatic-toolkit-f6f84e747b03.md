---
topics: ["input-routing", "window-observation", "documentation", "foreground", "verification"]
sources: ["git:cua-programmatic-toolkit:f6f84e747b03a276d3a47966537cf680f2a9db5b", "git:cua-programmatic-toolkit:8eaf57017c00bb6569eee2944abfcc8acc8cf67e", "git:cua-programmatic-toolkit:6795507f3f703b714339fa60b50a2f522103e922", "git:cua-programmatic-toolkit:7dc336a69acd6d8a8e0f3f8e7c399fb91897784d", "git:cua-programmatic-toolkit:d460745a1fa21d89f1f576ab2b2d3b03e97609f7", "git:cua-programmatic-toolkit:b98b90013894caefd81f5ff35ce6d9e3a9fa148e", "git:cua-programmatic-toolkit:6fb73b753a1c0bfbc663b7a38940d80a53040ee7"]
---

# 前身 · Keep image pointer membership refresh on visual window facts 等 7 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/research`、`tests/fixtures`、`tests`、`tests/sdk`。

## Keep image pointer membership refresh on visual window facts

2026-10-30T07:10+08:00 · `f6f84e747b03a276d3a47966537cf680f2a9db5b`

源码或验证入口 `src/interaction/write/ui/pipeline.py`、`tests/fixtures/v5-driver.py`、`tests/sdk/interaction/write/test_ui_image_membership.py`、`tests/sdk/interaction/write/test_image_pointer_directory_profile.py`。

## docs(control): preserve Force Quit hotkey evidence and limits

2026-10-30T07:41+08:00 · `8eaf57017c00bb6569eee2944abfcc8acc8cf67e`

源码或验证入口 `docs/research/control/README.md`、`docs/research/control/force-quit-hotkey-evidence-2026-10-30.zh-CN.md`。

## [macos] Preserve physical pointer targets after key preparation

2026-10-30T07:54+08:00 · `6795507f3f703b714339fa60b50a2f522103e922`

源码或验证入口 `src/backends/macos/Sources/Control/ForegroundAssist.swift`、`src/backends/macos/Sources/Control/NativePointerUnit.swift`、`src/backends/macos/Sources/Control/NativePointerSystem.swift`、`src/backends/macos/Sources/Control/Click/NativeClickModel.swift` 等。

## Record actual keyboard event fields on diagnostic opt-in

2026-10-30T08:13+08:00 · `7dc336a69acd6d8a8e0f3f8e7c399fb91897784d`

源码或验证入口 `src/backends/macos/Sources/Runtime/NativeInputActivity.swift`、`tests/tools/maintenance/test_input_activity.py`、`src/backends/macos/Tests/Runtime/NativeInputActivityTests.swift`、`docs/research/control/README.md` 等。

## [macos] Preserve declarations for cold pointer preparation

2026-10-30T08:15+08:00 · `d460745a1fa21d89f1f576ab2b2d3b03e97609f7`

源码或验证入口 `src/backends/macos/Sources/Control/NativePointerUnit.swift`、`src/backends/macos/Sources/Control/NativePointerSystem.swift`、`src/backends/macos/Sources/Control/Click/NativeClickModel.swift`、`src/backends/macos/Sources/Control/Click/Passes/PrepareNativeClickForeground.swift` 等。

## Allow prepared pointer clicks on nonkey windows

2026-10-30T08:26+08:00 · `b98b90013894caefd81f5ff35ce6d9e3a9fa148e`

源码或验证入口 `src/backends/macos/Sources/Control/ForegroundAssist.swift`、`src/backends/macos/Sources/Control/NativePointerUnit.swift`、`src/backends/macos/Sources/Control/NativePointerSystem.swift`、`src/backends/macos/Sources/Control/Click/NativeClickModel.swift` 等。

## Record desktop keyboard focus query and validation evidence

2026-10-30T09:16+08:00 · `6fb73b753a1c0bfbc663b7a38940d80a53040ee7`

源码或验证入口 `src/backends/macos/Sources/Capture/DesktopCapture.swift`、`src/backends/macos/Sources/Control/BackgroundEvents.swift`、`src/backends/macos/Sources/Control/NativeDesktopUnit.swift`、`src/backends/macos/Sources/Capture/DesktopInputEvidence.swift` 等。

[同月目录](INDEX.md)
