---
topics: ["window-observation"]
sources: ["git:cua-programmatic-toolkit:de12685ba1cb3ecc09b606d9c141671be3937ef1", "git:cua-programmatic-toolkit:953b434560785757d34f0b95098542de97595557", "git:cua-programmatic-toolkit:d47bae9251d3db4a0d441ec51d6e19dcc2ae34ae", "git:cua-programmatic-toolkit:c3c4f502e56fb746ee68c853905885ca402fcc82", "git:cua-programmatic-toolkit:4d78fa29aac1e6320bfb41e48d0c86172137a86b", "git:cua-programmatic-toolkit:baf18d13171ae279e8ad6e85a6e7b1f4e869b746", "git:cua-programmatic-toolkit:c4db255ef3154931cc15e7be131ad2b4d76c95db"]
---

# 前身 · Retain row popup choices through exact control-window evidence 等 7 项

2026-11-04 的前身本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `src/backends`、`src/interaction`、`tests/sdk`、`docs/design`、`src/session`。

## Retain row popup choices through exact control-window evidence

2026-11-04T00:47+08:00 · `de12685ba1cb3ecc09b606d9c141671be3937ef1`

源码或验证入口 `src/backends/macos/Sources/Control/NativeActionUnit.swift`、`src/backends/macos/Sources/Windowing/NativePopupAXFacts.swift`、`src/backends/macos/Sources/Objects/NativePopupOwnerStamp.swift`、`src/backends/macos/Sources/Windowing/NativePopupAttachment.swift` 等。

## Record bounded popup observation witnesses without extra queries

2026-11-04T01:20+08:00 · `953b434560785757d34f0b95098542de97595557`

源码或验证入口 `src/backends/macos/Sources/Read/NativeFactCollector.swift`、`src/backends/macos/Sources/Windowing/NativePopupAXFacts.swift`、`src/backends/macos/Tests/README.md`、`src/backends/macos/Tests/Windowing/NativePopupAXFactsTests.swift`。

## Observe application content without an accessibility window root

2026-11-04T06:37+08:00 · `d47bae9251d3db4a0d441ec51d6e19dcc2ae34ae`

源码或验证入口 `src/native/semantics.py`、`src/session/interfaces.py`、`src/interaction/agent/pipeline.py`、`src/interaction/read/views/pipeline.py` 等。

## Preserve application arrays when AX count methods are unsupported

2026-11-04T06:59+08:00 · `c3c4f502e56fb746ee68c853905885ca402fcc82`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Read/NativeApplicationContent.swift`、`src/backends/macos/Tests/Read/NativeApplicationContentTests.swift`。

## Preserve exact native modal exclusions in partial window discovery

2026-11-04T07:07+08:00 · `4d78fa29aac1e6320bfb41e48d0c86172137a86b`

A closed Go To sheet could remain unknown after a partial attached-tree scan and invalidate the App canvas. Reuse exact native presence evidence and carry current exclusions through the directory contract to the membership owner, retaining AX lifetim…

源码或验证入口 `src/protocol/records.py`、`src/protocol/directory.py`、`src/session/interfaces.py`、`src/interaction/query/instances/membership.py` 等。

## Observe application content without an accessibility window root

2026-11-04T07:10+08:00 · `baf18d13171ae279e8ad6e85a6e7b1f4e869b746`

源码或验证入口 `src/native/semantics.py`、`src/session/interfaces.py`、`src/interaction/agent/pipeline.py`、`src/interaction/read/views/pipeline.py` 等。

## Preserve application arrays when AX count methods are unsupported

2026-11-04T07:10+08:00 · `c4db255ef3154931cc15e7be131ad2b4d76c95db`

源码或验证入口 `src/backends/macos/Sources/Read/NativeDirectory.swift`、`src/backends/macos/Sources/Read/NativeApplicationContent.swift`、`src/backends/macos/Tests/Read/NativeApplicationContentTests.swift`。

[同月目录](INDEX.md)
