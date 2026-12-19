---
topics: ["window-observation", "build-runtime"]
sources: ["git:cua-programmatic-toolkit:be8c3fcad050128faf914c3ce134fc437b7df059", "git:cua-programmatic-toolkit:cb22aa15363c91e6ae74905a72d5488b7a275e9a", "git:cua-programmatic-toolkit:6eded81ce9653b61196d1884db3dffc0cd9a7f7b", "git:cua-programmatic-toolkit:4c963815012b3209b7fcee265d989c0db9445137", "git:cua-programmatic-toolkit:547b31e03b443ec83c212c67d256f8c1052d5800", "git:cua-programmatic-toolkit:668017fdcde3eff7d008b235c38194340c1a3ac6", "git:cua-programmatic-toolkit:02fe34a30eaae5b40b06ae41dd8d454c77cc97a5"]
---

# [macOS] 前身 · chore(macos): trace existing application-menu membership queries 等 7 项

2026-10-31 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`tests`、`tests/sdk`、`docs/design`。

## chore(macos): trace existing application-menu membership queries

2026-10-31T07:11+08:00 · `be8c3fcad050128faf914c3ce134fc437b7df059`

源码或验证入口 `src/backends/macos/Sources/Objects/AXRead.swift`、`src/backends/macos/Sources/Windowing/NativeContainment.swift`、`src/backends/macos/Sources/Windowing/NativeScopeResolver.swift`、`src/backends/macos/Sources/Windowing/NativeMenuMembershipQuery.swift` 等。

## chore(macos): trace existing application-menu membership queries

2026-10-31T07:18+08:00 · `cb22aa15363c91e6ae74905a72d5488b7a275e9a`

源码或验证入口 `src/backends/macos/Sources/Objects/AXRead.swift`、`src/backends/macos/Sources/Windowing/NativeContainment.swift`、`src/backends/macos/Sources/Windowing/NativeScopeResolver.swift`、`src/backends/macos/Sources/Windowing/NativeMenuMembershipQuery.swift` 等。

## diagnostics: join menu context to scope window snapshot

2026-10-31T12:15+08:00 · `6eded81ce9653b61196d1884db3dffc0cd9a7f7b`

源码或验证入口 `src/backends/macos/Sources/Control/NativeMenuUnit.swift`、`src/backends/macos/Sources/Windowing/NativeMenuContext.swift`、`src/backends/macos/Sources/Windowing/NativeScopeResolver.swift`、`src/backends/macos/Sources/Windowing/NativeMenuContextIdentity.swift` 等。

## diagnostics: join menu context to scope window snapshot

2026-10-31T12:21+08:00 · `4c963815012b3209b7fcee265d989c0db9445137`

源码或验证入口 `src/backends/macos/Sources/Control/NativeMenuUnit.swift`、`src/backends/macos/Sources/Windowing/NativeMenuContext.swift`、`src/backends/macos/Sources/Windowing/NativeScopeResolver.swift`、`src/backends/macos/Sources/Windowing/NativeMenuContextIdentity.swift` 等。

## Describe completed startup reads in observation notices

2026-10-31T15:45+08:00 · `547b31e03b443ec83c212c67d256f8c1052d5800`

源码或验证入口 `src/interaction/read/app.py`、`src/interaction/read/views/pipeline.py`、`src/interaction/read/presentation/startup_notice.py`、`tests/integration/sdk/test_cold_application_path.py` 等。

## Describe completed startup reads in observation notices

2026-10-31T15:50+08:00 · `668017fdcde3eff7d008b235c38194340c1a3ac6`

源码或验证入口 `src/interaction/read/app.py`、`src/interaction/read/views/pipeline.py`、`src/interaction/read/presentation/startup_notice.py`、`tests/integration/sdk/test_cold_application_path.py` 等。

## Preserve uncertainty when an element is absent from a read

2026-10-31T23:30+08:00 · `02fe34a30eaae5b40b06ae41dd8d454c77cc97a5`

源码或验证入口 `src/interaction/read/element/selection.py`、`tests/fixtures/FactBindingReadFault.md`、`tests/sdk/interaction/read/element/test_binding_coherence.py`。

[同月目录](INDEX.md)
