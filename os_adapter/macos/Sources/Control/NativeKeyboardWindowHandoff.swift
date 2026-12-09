// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A window-scoped key or literal insertion in the foreground application
/// can need a temporary document selection held through dispatch.
@MainActor struct NativeKeyboardWindowHandoff {
    let previous: NativeForegroundWindow
    let selected: NativeForegroundWindow

    static func supportsInput(_ kind: NativeKeyboardIntent.Kind) -> Bool {
        kind == .key || kind == .insert
    }

    static func candidate(
        _ unit: NativeKeyboardUnit, kind: NativeKeyboardIntent.Kind, windowScoped: Bool,
        state: NativeKeyboardUnit.State? = nil
    ) throws -> Self? {
        guard supportsInput(kind), windowScoped, unit.windowCommandScope, unit.element == nil,
            unit.receiverRelation == nil, BackgroundTarget(unit.application).isForeground
        else { return nil }
        let current = try state ?? unit.sample()
        guard current.windowRouteBeforeDelivery == "no", current.surface.map({ CFEqual($0, unit.window) }) == true,
            current.window.map({ CFEqual($0, unit.window) }) == true,
            AXAccess.read(unit.window, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
            let id = BackgroundEvents.nativeWindowID(unit.window),
            let previous = NativeForegroundWindow.focused(unit.application.processIdentifier),
            let previousID = previous.id, previousID != id, current.reportedFocusWindowID == previousID
        else { return nil }
        guard try NativeReadiness.probeRoute(check: RequestDiagnostics.checkCancellation, probe: {
            try BackgroundEvents.requireKeyboardRoute()
            return true
        }) else { return nil }
        return Self(previous: previous, selected: .init(element: unit.window, id: id))
    }

    func prepare(
        _ unit: NativeKeyboardUnit, in scope: NativeForegroundRestorationScope,
        check: () throws -> Void, onPreparation: (String) -> Void
    ) async throws -> NativeKeyboardUnit.State {
        try check()
        try scope.claimLocalWindowSelection(previous: previous, selected: selected)
        let document = NativeDocumentContext(application: unit.application, window: unit.window)
        try document.select(check: {
            try check()
            try scope.validateLocalWindowSelection()
        }, onPreparation: onPreparation, onNativePreparation: scope.record)
        for turn in 0..<4 {
            try check()
            try scope.validateLocalWindowSelection()
            let current = try unit.sample()
            if current.foreground, current.receives(nil) {
                try scope.validateLocalWindowSelection(requireSelected: true)
                return current
            }
            if turn < 3 { try await Task.sleep(for: .milliseconds(15)) }
        }
        throw NativePreparationUnavailable(description: "the selected window did not accept local keyboard focus")
    }
}
