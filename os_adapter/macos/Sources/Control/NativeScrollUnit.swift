// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Execute Python's exact region -> bar -> page-button selection. This unit
/// never finds a different button, walks into another scrolling region, focuses
/// the app, or falls back to wheel input after an uncertain page action.
@MainActor struct NativeScrollUnit {
    private struct PageControlUnavailable: ClassifiedFailure, CustomStringConvertible {
        let code: FailureCode
        let description: String
    }

    @MainActor struct Queries {
        var read: @MainActor (AXUIElement, String) -> AXRead<CFTypeRef> = AXAccess.read
        var pageBarChildren: @MainActor (AXUIElement) throws -> [AXUIElement] = NativeScrollUnit.children
        var actions: (AXUIElement) -> [String]? = { button in
            var actions: CFArray?
            guard AXUIElementCopyActionNames(button, &actions) == .success else { return nil }
            return actions as? [String]
        }
        var press: (AXUIElement) -> AXError = { AXMessaging.performAction($0, kAXPressAction as CFString) }
    }

    let requested: AXUIElement
    let region: AXUIElement
    let bar: AXUIElement
    let button: AXUIElement
    let queries: Queries

    init(
        requested: AXUIElement, region: AXUIElement, bar: AXUIElement, button: AXUIElement,
        queries: Queries = .init()
    ) {
        self.requested = requested
        self.region = region
        self.bar = bar
        self.button = button
        self.queries = queries
    }

    private func read(_ element: AXUIElement, _ key: String) throws -> CFTypeRef? {
        let auxiliary = !CFEqual(element, requested) && !CFEqual(element, region)
            && (CFEqual(element, bar) || CFEqual(element, button))
        return try Self.read(element, key, query: queries.read, auxiliary: auxiliary)
    }

    private static func read(
        _ element: AXUIElement, _ key: String,
        query: @MainActor (AXUIElement, String) -> AXRead<CFTypeRef>, auxiliary: Bool = false
    ) throws -> CFTypeRef? {
        try RequestDiagnostics.checkCancellation()
        switch query(element, key) {
        case .value(let value): return value
        case .unsupported: return nil
        case .invalid:
            if auxiliary {
                throw PageControlUnavailable(code: .staleTarget, description: "native scrolling object expired")
            }
            throw DriverError("native scrolling object expired", code: .staleTarget)
        case .unavailable(let error):
            if error == .noValue { return nil }
            throw DriverError("native scrolling relationship is unavailable", code: .inputUnavailable)
        }
    }

    private func element(_ value: AXUIElement, _ key: String) throws -> AXUIElement? {
        try Self.element(try read(value, key))
    }

    private static func element(_ raw: CFTypeRef?) throws -> AXUIElement? {
        guard let raw else { return nil }
        guard CFGetTypeID(raw) == AXUIElementGetTypeID() else {
            throw DriverError("native scroll relationship has an invalid type", code: .staleTarget)
        }
        return unsafeDowncast(raw, to: AXUIElement.self)
    }

    private func validateParent(_ child: AXUIElement, expected: AXUIElement) throws {
        var current = child, seen = [child]
        for _ in 0..<40 {
            guard let parent = try element(current, kAXParentAttribute) else { return }
            if CFEqual(parent, expected) { return }
            let role = try read(parent, kAXRoleAttribute) as? String
            guard !seen.contains(where: { CFEqual($0, parent) }), [kAXGroupRole, kAXUnknownRole].contains(role ?? "")
            else {
                throw DriverError("the selected scrolling relationship has conflicting ownership", code: .staleTarget)
            }
            seen.append(parent)
            current = parent
        }
        throw DriverError("scrolling parent validation exceeded its depth budget", code: .inputUnavailable)
    }

    func validate(direction: String? = nil) throws {
        try validateOriginalRegion()
        do {
            try validateReceiver(direction: direction)
        } catch let error as PageControlUnavailable {
            // Only the page candidate changed. Recheck the addressed viewport
            // before allowing an independent route in the same operation.
            try validateOriginalRegion()
            throw NativeRouteUnavailable(description: error.description)
        }
    }

    private func validateOriginalRegion() throws {
        try Self.validateOriginalRegion(requested: requested, region: region, read: queries.read)
    }

    static func validateOriginalRegion(
        requested: AXUIElement, region: AXUIElement,
        read: @MainActor (AXUIElement, String) -> AXRead<CFTypeRef> = AXAccess.read
    ) throws {
        // The nearest scrolling ancestor is part of the selected route. A
        // later nested scroller cannot silently redirect this request outward.
        var current = requested, seen = [AXUIElement](), found = false
        for _ in 0..<40 {
            guard !seen.contains(where: { CFEqual($0, current) }) else { break }
            seen.append(current)
            let role = try Self.read(current, kAXRoleAttribute, query: read) as? String
            guard role != nil else {
                throw DriverError("scrolling ancestor role is unavailable", code: .inputUnavailable)
            }
            if [kAXScrollAreaRole, kAXScrollBarRole].contains(role ?? "") {
                found = CFEqual(current, region)
                break
            }
            if [kAXWindowRole, kAXSheetRole, kAXApplicationRole].contains(role ?? "") { break }
            guard let parent = try element(Self.read(current, kAXParentAttribute, query: read)) else { break }
            current = parent
        }
        guard found else {
            throw DriverError("the nearest scrolling region changed or cannot be confirmed", code: .inputUnavailable)
        }
    }

    private func validateReceiver(direction: String?) throws {
        guard try read(bar, kAXRoleAttribute) as? String == kAXScrollBarRole,
            try read(button, kAXRoleAttribute) as? String == kAXButtonRole
        else { throw DriverError("the selected native scroll control changed", code: .staleTarget) }
        let orientation = try read(bar, kAXOrientationAttribute) as? String
        let subrole = try read(button, kAXSubroleAttribute) as? String
        guard ["AXIncrementPage", "AXDecrementPage"].contains(subrole ?? "") else {
            throw DriverError("the selected button is no longer a page control", code: .staleTarget)
        }
        let relationships: [String]
        if let direction {
            let spec = NativeScrollAction.pageButtonSpec(direction: direction, pages: 1)!
            if CFEqual(region, bar), orientation != spec.orientation {
                throw DriverError(
                    "the addressed scroll bar does not confirm the requested axis", code: .inputUnavailable)
            }
            try NativeScrollAction.validateScrollBar(
                role: kAXScrollBarRole, orientation: orientation, enabled: nil, spec: spec)
            guard subrole == spec.subrole else {
                throw DriverError("page action does not match the requested direction", code: .invalidRequest)
            }
            relationships = [spec.scrollBar]
        } else {
            relationships = ["AXVerticalScrollBar", "AXHorizontalScrollBar"]
        }
        if !CFEqual(region, bar) {
            var linked = false
            for key in relationships {
                if try element(region, key).map({ CFEqual($0, bar) }) == true {
                    linked = true
                    break
                }
            }
            guard linked else {
                throw PageControlUnavailable(code: .inputUnavailable, description: "the selected scroll bar left its region")
            }
            try validateParent(bar, expected: region)
        }
        try validateParent(button, expected: bar)
        guard try queries.pageBarChildren(bar).contains(where: { CFEqual($0, button) }) else {
            throw PageControlUnavailable(
                code: .inputUnavailable, description: "the selected page button is no longer in the selected scroll bar")
        }
        // The requested content identifies the viewport; the selected region,
        // bar and page button own the scrolling operation. A disabled content
        // item remains an identity/containment anchor, not an extra permission.
        for control in [region, bar, button] {
            if try read(control, kAXEnabledAttribute) as? Bool == false {
                throw DriverError("the selected scrolling control is disabled", code: .inputUnavailable)
            }
        }
        guard queries.actions(button)?.filter({ $0 == kAXPressAction }).count == 1 else {
            throw DriverError("the page button no longer declares its press action", code: .inputUnavailable)
        }
    }

    private static func children(_ bar: AXUIElement) throws -> [AXUIElement] {
        var count: CFIndex = 0
        guard AXUIElementGetAttributeValueCount(bar, kAXChildrenAttribute as CFString, &count) == .success,
            (1...256).contains(count)
        else {
            throw DriverError("scroll-bar children cannot be checked within the native budget", code: .inputUnavailable)
        }
        var raw: CFArray?
        guard AXUIElementCopyAttributeValues(bar, kAXChildrenAttribute as CFString, 0, count, &raw) == .success,
            let children = raw as? [AXUIElement], children.count == count
        else {
            throw DriverError(
                "the selected page button is no longer in the selected scroll bar", code: .inputUnavailable)
        }
        return children
    }

    func perform(
        _ request: NativeScrollIntent, check: () throws -> Void, checkContinuation: () throws -> Void,
        onDispatch: () throws -> Void, onAccepted: () -> Void
    ) async throws {
        for page in 0..<request.pages {
            await Task.yield()
            if page == 0 {
                try check()
                try validate(direction: request.direction)
            } else {
                // The accepted page can recycle the row that located this viewport.
                // The remaining pages belong to the same live region and controls.
                try checkContinuation()
                guard let role = try read(region, kAXRoleAttribute) as? String,
                    [kAXScrollAreaRole, kAXScrollBarRole].contains(role)
                else { throw DriverError("the original native scrolling region changed", code: .staleTarget) }
                try validateReceiver(direction: request.direction)
            }
            try onDispatch()
            let status = queries.press(button)
            guard status == .success else {
                throw DriverError(
                    "native page action returned AX error \(status.rawValue); effect unknown, not retried",
                    code: .executionUnknown, effect: .possible)
            }
            onAccepted()
        }
    }
}
