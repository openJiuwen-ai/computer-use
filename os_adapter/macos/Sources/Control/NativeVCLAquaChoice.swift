// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// The qualified Aqua VCL ListBox publishes its live list as AXMenu.
/// AXSelectedChildren sets the pending choice and the opener's AXShowMenu
/// toggles this same list closed, committing it through EndPopupMode.
@MainActor enum NativeVCLAquaChoice {
    struct Contract: Equatable {
        let family = "macos.axSelection.vclAquaChoice.v1"
        let process: NativeProcessIdentity
        let windowID: CGWindowID
        let popupID: CGWindowID
        fileprivate let element: AXUIElement
        fileprivate let menu: AXUIElement
        fileprivate let opener: AXUIElement
        fileprivate let ordered: [AXUIElement]

        static func == (a: Self, b: Self) -> Bool {
            a.process == b.process && a.windowID == b.windowID && a.popupID == b.popupID
                && CFEqual(a.element, b.element) && CFEqual(a.menu, b.menu) && CFEqual(a.opener, b.opener)
                && a.ordered.count == b.ordered.count && zip(a.ordered, b.ordered).allSatisfy { CFEqual($0, $1) }
        }
    }

    private static let showMenu = "AXShowMenu"
    private static let selected = "AXSelectedChildren"

    static func sample(
        element: AXUIElement, application: NSRunningApplication, window: AXUIElement
    ) throws -> Contract? {
        guard role(element) == kAXMenuItemRole, let process = NativeProcessIdentity.read(application.processIdentifier),
            let state = try sampleState(element: element, window: window, process: process),
            NativeMappedInputProvider.aquaVCL.isLoaded(in: process)
        else { return nil }
        return state.contract
    }

    static func execute(
        element: AXUIElement, application: NSRunningApplication, window: AXUIElement, contract: Contract,
        check: @MainActor () throws -> Void, onDispatch: @MainActor () throws -> Void,
        onReturned: @MainActor () -> Void
    ) throws -> NativeElementControl.ActionResult {
        try check()
        guard NativeProcessIdentity.read(application.processIdentifier) == contract.process,
            let before = try sampleState(element: element, window: window, process: contract.process),
            before.contract == contract
        else { throw NativeRouteUnavailable(description: "the original VCL choice popup is no longer available") }

        let alreadySelected = CFEqual(before.chosen, element)
        try commit(alreadySelected: alreadySelected, select: {
            var called = false
            let status = try AXMessaging.setAttributeValue(
                contract.menu, selected as CFString, [element] as CFArray, window: contract.windowID
            ) {
                try check()
                try onDispatch()
                called = true
            }
            guard status == .success else {
                if called {
                    throw DriverError("VCL list selection returned AX error \(status.rawValue)",
                                      code: .executionUnknown, effect: .possible)
                }
                throw NativeRouteUnavailable(description: "the VCL choice selection call could not be configured")
            }
            onReturned()
        }, retainsChoice: {
            try check()
            guard let pending = try sampleState(element: element, window: window, process: contract.process) else {
                return false
            }
            return pending.contract == contract && CFEqual(pending.chosen, element)
        }, close: {
            var dispatchFailure: Error?
            var called = false
            let status = AXMessaging.performAction(
                allowCall: {
                    do {
                        try check()
                        try onDispatch()
                        called = true
                        return true
                    } catch {
                        dispatchFailure = error
                        return false
                    }
                },
                contract.opener, showMenu as CFString, window: contract.windowID)
            if let dispatchFailure { throw dispatchFailure }
            guard status == .success else {
                if called {
                    throw DriverError("VCL list commit returned AX error \(status.rawValue)",
                                      code: .executionUnknown, effect: alreadySelected ? .possible : .partial)
                }
                throw NativeRouteUnavailable(description: "the VCL choice commit call could not be configured")
            }
            onReturned()
        })

        return .init(verified: false, detail: "Dispatched the selected-item commit through the original VCL popup control.")
    }

    static func commit(
        alreadySelected: Bool, select: () throws -> Void, retainsChoice: () throws -> Bool, close: () throws -> Void
    ) throws {
        if !alreadySelected { try select() }
        do {
            guard try retainsChoice() else {
                throw NativeRouteUnavailable(description: "the original VCL popup did not retain the exact selected item")
            }
            try close()
        } catch {
            if !alreadySelected, let unavailable = error as? NativeRouteUnavailable {
                throw DriverError(unavailable.description, code: .inputUnavailable, effect: .partial)
            }
            throw error
        }

    }

    private static func role(_ element: AXUIElement) -> String? {
        AXAccess.read(element, kAXRoleAttribute).value as? String
    }

    private static func actions(_ element: AXUIElement) -> [String]? {
        var raw: CFArray?
        guard AXUIElementCopyActionNames(element, &raw) == .success else { return nil }
        return raw as? [String]
    }

    private static func scoped(_ element: AXUIElement, pid: pid_t, window: AXUIElement, id: CGWindowID) -> Bool {
        var publicPID: pid_t = 0
        return AXUIElementGetPid(element, &publicPID) == .success && publicPID == pid
            && BackgroundEvents.accessibilityProcessID(element) == pid
            && BackgroundEvents.nativeWindowID(element) == id
            && [kAXWindowAttribute, kAXTopLevelUIElementAttribute].allSatisfy { attribute in
                AXAccess.element(element, attribute).map { CFEqual($0, window) } == true
            }
    }

    private static func sampleState(
        element: AXUIElement, window: AXUIElement, process: NativeProcessIdentity
    ) throws -> (contract: Contract, chosen: AXUIElement)? {
        try RequestDiagnostics.checkCancellation()
        let pid = process.pid
        let app = AXUIElementCreateApplication(pid)
        guard role(element) == kAXMenuItemRole,
            let id = BackgroundEvents.nativeWindowID(window),
            AXAccess.element(app, kAXFocusedWindowAttribute).map({ CFEqual($0, window) }) == true,
            let menu = AXAccess.element(element, kAXParentAttribute), role(menu) == kAXMenuRole,
            let opener = AXAccess.element(menu, kAXParentAttribute), role(opener) == kAXPopUpButtonRole,
            [element, menu, opener].allSatisfy({ scoped($0, pid: pid, window: window, id: id) }),
            [element, menu, opener].allSatisfy({ AXAccess.read($0, kAXEnabledAttribute).value as? Bool == true }),
            actions(element) == [], actions(opener) == [showMenu],
            AXAccess.elements(opener, kAXChildrenAttribute, limit: 64)?.filter({ CFEqual($0, menu) }).count == 1,
            let ordered = AXAccess.elements(menu, kAXChildrenAttribute, limit: 256),
            ordered.filter({ CFEqual($0, element) }).count == 1,
            AXAccess.writable(menu, selected).value == true,
            let selectedChildren = AXAccess.elements(menu, selected, limit: 2), selectedChildren.count == 1,
            let chosen = selectedChildren.first, ordered.filter({ CFEqual($0, chosen) }).count == 1,
            let extent = WindowGeometry.hint(menu)?.frame, let itemFrame = WindowGeometry.hint(element)?.frame,
            extent.width > 1, extent.height > 1, itemFrame.width > 1, itemFrame.height > 1,
            extent.contains(itemFrame),
            let popup = attachedPopup(pid: pid, parent: id, frame: extent),
            NativeProcessIdentity.read(pid) == process
        else { return nil }
        try RequestDiagnostics.checkCancellation()
        return (
            .init(process: process, windowID: id, popupID: popup, element: element, menu: menu, opener: opener,
                  ordered: ordered), chosen)
    }

    private static func attachedPopup(pid: pid_t, parent: CGWindowID, frame: CGRect) -> CGWindowID? {
        guard let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]]
        else { return nil }
        let candidates = rows.compactMap { row -> CGWindowID? in
            guard (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid,
                (row[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 0 > 0,
                let wid = (row[kCGWindowNumber as String] as? NSNumber)?.uint32Value, wid != parent,
                let raw = row[kCGWindowBounds as String] as? [String: Any],
                let bounds = CGRect(dictionaryRepresentation: raw as CFDictionary),
                WindowSelection.sameFrame(frame, bounds)
            else { return nil }
            return wid
        }
        guard candidates.count == 1, let popup = candidates.first,
            NativeWindowParents.read([popup])?[popup] == parent
        else { return nil }
        return popup
    }

}
