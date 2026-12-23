// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

/// The handshake, request validation and exhaustive dispatch share one wire vocabulary.
enum NativeGlobalInputKind: String, CaseIterable {
    case showWindow, click, scroll, drag, key, insert, paste
    case dragBegin = "drag_begin"
    case dragMove = "drag_move"
    case dragEnd = "drag_end"

    case replace, focus, openMenu, action

    var requiresWindowPoint: Bool {
        switch self {
        case .replace, .focus, .openMenu, .action: true
        default: false
        }
    }

    static let capabilities = allCases.filter { !$0.requiresWindowPoint }.map { "nativeGlobalInput:" + $0.rawValue }
}
