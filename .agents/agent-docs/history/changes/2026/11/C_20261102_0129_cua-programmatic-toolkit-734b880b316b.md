---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:734b880b316bff8d4d047f304098d4cf10ed7a32", "git:cua-programmatic-toolkit:2da3cea74bd2e46c8a467a8a74928dbe82aaa013", "git:cua-programmatic-toolkit:1b1d79ae8e71bce004cd947d13dea2198dedc8ef", "git:cua-programmatic-toolkit:a7798070512f67c04818b8c86a8c54e25be6ecd6", "git:cua-programmatic-toolkit:3a9a21acd7c021c56f1b3c4ab9ec59c9be790ace", "git:cua-programmatic-toolkit:f95ada9f38bc03156ed8a5b22f3df4b7973451b5", "git:cua-programmatic-toolkit:2e5e95fa4d5a8e99af9c13b9286ddfd021053f5e"]
---

# [Windows] 前身 · Clarify Windows exclusive input resource priority 等 7 项

2026-11-02 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`docs/guides`、`tests`。

## Clarify Windows exclusive input resource priority

2026-11-02T01:29+08:00 · `734b880b316bff8d4d047f304098d4cf10ed7a32`

源码或验证入口 `docs/guides/windows.md`。

## Clarify Windows exclusive input resource priority

2026-11-02T01:35+08:00 · `2da3cea74bd2e46c8a467a8a74928dbe82aaa013`

源码或验证入口 `docs/guides/windows.md`。

## Distinguish window-local menu bars from application menus

2026-11-02T11:40+08:00 · `1b1d79ae8e71bce004cd947d13dea2198dedc8ef`

源码或验证入口 `src/backends/macos/Sources/Control/NativeActionUnit.swift`、`src/backends/macos/Sources/Control/NativeActionAdmission.swift`、`src/backends/macos/Tests/Control/NativeActionAdmissionTests.swift`。

## Distinguish window-local menu bars from application menus

2026-11-02T11:43+08:00 · `a7798070512f67c04818b8c86a8c54e25be6ecd6`

源码或验证入口 `src/backends/macos/Sources/Control/NativeActionUnit.swift`、`src/backends/macos/Sources/Control/NativeActionAdmission.swift`、`src/backends/macos/Tests/Control/NativeActionAdmissionTests.swift`。

## Keep native menu tracking across document preparation

2026-11-02T13:06+08:00 · `3a9a21acd7c021c56f1b3c4ab9ec59c9be790ace`

源码或验证入口 `src/backends/macos/Sources/Control/NativeMenuUnit.swift`、`src/backends/macos/Sources/Control/Click/NativeClickPipeline.swift`、`src/backends/macos/Sources/Control/Click/Passes/DispatchNativeClick.swift`、`src/backends/macos/Sources/Control/Click/NativeClickPreparationPipeline.swift` 等。

## Retain verified native child windows in input scope

2026-11-02T18:15+08:00 · `f95ada9f38bc03156ed8a5b22f3df4b7973451b5`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Windowing/NativeInputWindowRelations.swift`、`src/backends/macos/Tests/Read/NativeInputWindowScopeTests.swift`。

## Retain native popup ownership and use menu mouse tracking

2026-11-02T18:49+08:00 · `2e5e95fa4d5a8e99af9c13b9286ddfd021053f5e`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Control/NativePointerSystem.swift`、`src/backends/macos/Sources/Windowing/NativeMenuSurfaces.swift`、`src/backends/macos/Sources/Windowing/NativeInputWindowRelations.swift` 等。

[同月目录](INDEX.md)
