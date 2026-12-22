// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

/// The handshake, request validation and exhaustive dispatch share one wire vocabulary.
enum NativeGlobalInputKind: String, CaseIterable {
    case showWindow, click, scroll, drag, key, insert, paste
    case dragBegin = "drag_begin"
    case dragMove = "drag_move"
    case dragEnd = "drag_end"

    static let capabilities = allCases.map { "nativeGlobalInput:" + $0.rawValue }
}
