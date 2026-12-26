// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Control borrows fixed-scope resolution and original resource owners.
@MainActor struct NativeControlAccess {
    let scopes: any NativeScopeAccess
    let units: any NativeInputUnitAccess
    let captures: NativeCapture
    let desktop: () -> DesktopCapture
    let objects: any NativeControlObjectAccess
    let accessibilityActivation: AccessibilityActivation
    let sharing: WindowSharing
    let contracts: any NativeContractLookup
    let drags: NativeDragSession
    let recordEffect: () -> Void
    var windowReads: NativeChromiumWindowRead? = nil
    var observeField: NativeAppObserver.ObserveField?
    var waitAfterLatestChange: (@MainActor (NSRunningApplication, NativeAppObserver.Stamp, Int) async -> [String])?
    var openPanel = NativeOpenPanel()

    func settlePendingWebPress(
        _ target: [String: Any], action: String, check: @MainActor () throws -> Void
    ) async throws {
        guard action == kAXPressAction, let source = scopes.retainedForegroundSource(target), let element = source.element
        else { return }
        try await accessibilityActivation.settlePendingWebPress(
            application: source.application, element: element, check: check)
    }
}
