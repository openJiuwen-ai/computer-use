// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Hold a document selection through keyboard dispatch and return its predecessor.
@MainActor struct NativeKeyboardWindowHandoff {
    let previous: NativeForegroundWindow
    let selected: NativeForegroundWindow
    private let focusSamples: Int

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
        return Self(previous: previous, selected: .init(element: unit.window, id: id), focusSamples: 4)
    }

    static func nativeEditor(
        _ unit: NativeKeyboardUnit, kind: NativeKeyboardIntent.Kind, state: NativeKeyboardUnit.State
    ) throws -> Self? {
        guard kind != .focus, state.windowRoute != "yes", unit.originalAddressedElement || unit.windowCommandScope,
            unit.receiverRelation == nil, unit.cellEditor == nil, let window = state.window, CFEqual(window, unit.window),
            BackgroundTarget(unit.application).isForeground,
            let previous = NativeForegroundWindow.focused(unit.application.processIdentifier),
            let previousID = previous.id, let id = BackgroundEvents.nativeWindowID(window), previousID != id,
            AXAccess.read(previous.element, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
            AXAccess.read(window, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
            AXAccess.writable(window, kAXMainAttribute).value == true,
            try NativeKeyboardTitleActivation.hasNativeTextTarget(window, pid: unit.application.processIdentifier,
                                                                 matching: unit.element)
        else { return nil }
        return Self(previous: previous, selected: .init(element: window, id: id), focusSamples: 20)
    }

    func prepare(
        _ unit: NativeKeyboardUnit, in scope: NativeForegroundRestorationScope,
        check: () throws -> Void, onPreparation: (String) -> Void
    ) async throws -> NativeKeyboardUnit.State {
        try check()
        try scope.claimLocalWindowSelection(previous: previous, selected: selected)
        let document = NativeDocumentContext(application: unit.application, window: unit.window)
        func checkSelection() throws {
            try check()
            try scope.validateLocalWindowSelection()
        }
        return try await Self.prepareForDispatch(maxSamples: focusSamples, check: checkSelection, select: {
            try document.select(check: checkSelection, onPreparation: onPreparation, onNativePreparation: scope.record)
        }, receiver: {
            let current = try unit.sample()
            guard current.foreground, current.receives(unit.element) else { return nil }
            try scope.validateLocalWindowSelection(requireSelected: true)
            return current
        })
    }

    static func prepareForDispatch<State>(
        maxSamples: Int, check: () throws -> Void, select: () throws -> Void, receiver: () throws -> State?
    ) async throws -> State {
        try check()
        try select()
        let until = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.3)
        for turn in 0..<maxSamples {
            try check()
            if let state = try receiver() { return state }
            guard turn + 1 < maxSamples, ProcessInfo.processInfo.systemUptime < until else { break }
            try await Task.sleep(for: .milliseconds(15))
        }
        throw NativePreparationUnavailable(description: "the selected document did not accept its keyboard input")
    }
}
