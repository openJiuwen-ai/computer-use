---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:03b703100304ea802f3a0b30b135cd81cc62e047", "git:cua-programmatic-toolkit:4d82d55fe62ccf3aa32add48d368fbcc6404e56c", "git:cua-programmatic-toolkit:05d4eb74e1f8767fe93de6615dbefc34ad780647", "git:cua-programmatic-toolkit:410b6733b727180e9c1e34d3dfbe4e3afec66f3c"]
---

# [macOS] 前身 · fix(macos): require physical event evidence for historical modal uncertainty 等 4 项

2026-10-30 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`src/client`、`tests/fixtures`、`tests/integrations`。

## fix(macos): require physical event evidence for historical modal uncertainty

2026-10-30T10:41+08:00 · `03b703100304ea802f3a0b30b135cd81cc62e047`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Capture/NativeCapture.swift`、`src/backends/macos/Sources/Capture/WindowCapture.swift`、`src/backends/macos/Sources/Control/NativePointerUnit.swift` 等。

## fix(read): preserve capture state in interface image delivery

2026-10-30T13:17+08:00 · `4d82d55fe62ccf3aa32add48d368fbcc6404e56c`

源码或验证入口 `src/client/images.py`、`src/interaction/read/presentation/headers.py`、`src/interaction/read/delivery/image_caption.py`、`src/interaction/read/presentation/window_state.py` 等。

## fix(read): preserve capture state in interface image delivery

2026-10-30T13:32+08:00 · `05d4eb74e1f8767fe93de6615dbefc34ad780647`

源码或验证入口 `src/client/images.py`、`src/interaction/read/presentation/headers.py`、`src/interaction/read/delivery/image_caption.py`、`src/interaction/read/presentation/window_state.py` 等。

## fix(read): preserve composed controls in heading sections

2026-10-30T14:14+08:00 · `410b6733b727180e9c1e34d3dfbe4e3afec66f3c`

源码或验证入口 `src/interaction/read/presentation/interface/regions/headings.py`、`src/interaction/read/presentation/interface/regions/algorithms/group_heading_sections.py`、`tests/sdk/interaction/read/presentation/interface/geometric/test_heading_compounds.py`。

[同月目录](INDEX.md)
