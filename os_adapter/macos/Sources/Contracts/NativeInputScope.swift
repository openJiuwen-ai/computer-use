// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

struct NativeInputScope {
    let wire: [String: Any]
    let application: NSRunningApplication
    let window: AXUIElement?
    let menuRoot: AXUIElement?
    let blocked: [String]
    struct WindowEvidence {
        let windows: [NativeApplicationAccess.Window]
        var nativeWindows: [NativeWindows.Window]? = nil
        var coverageComplete = false
    }
    /// One query's result, never a catalogue cache. Qualified popup checks use
    /// the same graph for fixed-root and original-owner modal boundaries.
    var windowEvidence: WindowEvidence? = nil

    var applicationContent = false

    func requireWindow() throws -> AXUIElement {
        guard menuRoot == nil, let window else {
            throw DriverError(
                "this input unit requires a window surface", code: .inputUnavailable)
        }
        return window
    }
}

/// An input condition and the source for constructing its unit, sampled together.
/// Never retained in a primitive contract. Later boundaries query inputBinding again.
struct NativeInputBinding {
    let wire: [String: Any]
    let blocked: [String]
    let node: String?
    let unit: NativeUnitTarget

    init(_ scope: NativeInputScope) {
        wire = scope.wire
        blocked = scope.blocked
        node = wire["node"] as? String
        unit = scope.window != nil && scope.menuRoot == nil && !scope.applicationContent
            ? .sampled(scope) : .live(wire)
    }

    init(_ scope: NativeCapture.InputScope) {
        wire = scope.entry.binding
        blocked = scope.blocked
        node = nil
        unit = .image(scope)
    }

    /// Popup and other qualified targets have their own input rules.
    init(wire: [String: Any], blocked: [String], node: String?) {
        self.wire = wire
        self.blocked = blocked
        self.node = node
        unit = .live(wire)
    }
}

/// Used only while building a unit. It cannot perform a dispatch check.
enum NativeUnitTarget {
    case sampled(NativeInputScope)
    case image(NativeCapture.InputScope)
    case live([String: Any])

    var wire: [String: Any] {
        switch self {
        case .sampled(let scope): return scope.wire
        case .image(let scope): return scope.entry.binding
        case .live(let wire): return wire
        }
    }

    @MainActor func resolve(_ query: ([String: Any]) throws -> NativeInputScope) throws -> NativeInputScope {
        switch self {
        case .sampled(let scope): return scope
        case .image(let scope): return try query(scope.entry.binding)
        case .live(let wire): return try query(wire)
        }
    }

    /// Borrow only the current scope. The original document and image
    /// transform are checked even during immediate unit construction.
    @MainActor func resolveCapture(_ query: ([String: Any]) throws -> NativeCapture.Input) throws -> NativeCapture.Input {
        switch self {
        case .image(let scope): return try scope.input()
        case .sampled(let scope): return try query(scope.wire)
        case .live(let wire): return try query(wire)
        }
    }
}
