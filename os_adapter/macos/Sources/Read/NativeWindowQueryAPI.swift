// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A single, synchronous window collection can reach the same object via
/// focus, ownership, declarations and child edges. Only a concrete role is
/// reusable. Missing or unknown roles must remain retryable. Never retain this
/// object in an application, request, input boundary or diagnostic recorder.
@MainActor final class NativeWindowRoleSamples {
    private var values = [AXUIElement: String]()

    func hasRole(_ element: AXUIElement) -> Bool { values[element] != nil }

    func read(_ element: AXUIElement, _ read: () -> String?) -> String? {
        if let value = values[element] { return value }
        let value = read()
        if let value, !value.isEmpty, value != kAXUnknownRole { values[element] = value }
        return value
    }
}

/// At most one discovery budget of previous leaf controls. Avoid asking
/// for an unbounded AXChildren value on lists, groups and other containers.
/// No earlier relation, role or identity is evidence for the next boundary.
struct NativeWindowLeafHints {
    static let controls: Set<String> = [
        kAXButtonRole, kAXCheckBoxRole, kAXRadioButtonRole, kAXStaticTextRole, kAXTextFieldRole, kAXImageRole,
        kAXSliderRole
    ]
    var process: NativeProcessIdentity?
    var roles = [AXUIElement: String]()
}

/// The existing collector's native query adapters. Tests replace these leaf
/// calls, not the collector, input-scope policy, or delivery loop.
@MainActor struct NativeWindowQueryAPI {
    /// Once WindowServer has supplied an on-screen scope, AX only supplements
    /// visual discovery with window roles and relations.
    static func visualRootDeadline() -> TimeInterval {
        min(ProcessInfo.processInfo.systemUptime + 0.15, RequestDiagnostics.deadline ?? .infinity)
    }

    /// Only intact, correctly typed slots can replace a getter. Keep
    /// unresolved fields and malformed arrays on the ordinary path.
    static func windowValues(
        _ keys: [String], status: AXError, raw: CFArray?, partialSheets: ([AXUIElement]) -> Void = { _ in }
    ) -> [String: AXRead<CFTypeRef>] {
        guard status == .success, let slots = raw as? [AnyObject], slots.count == keys.count else { return [:] }
        var facts = [String: AXRead<CFTypeRef>]()
        for (key, value) in zip(keys, slots) {
            let type = CFGetTypeID(value)
            switch key {
            case kAXFocusedWindowAttribute, kAXMainWindowAttribute, kAXParentAttribute, kAXFocusedUIElementAttribute:
                if type == AXUIElementGetTypeID() { facts[key] = .value(value) }
            case kAXRoleAttribute:
                if let role = value as? String, !role.isEmpty, role != kAXUnknownRole { facts[key] = .value(value) }
            case kAXSubroleAttribute, kAXTitleAttribute:
                if type == CFStringGetTypeID() { facts[key] = .value(value) }
            case kAXModalAttribute:
                if type == CFBooleanGetTypeID() { facts[key] = .value(value) }
            case "AXSheets", kAXChildrenAttribute, kAXWindowsAttribute:
                let decoded = AXAccess.typedElements(value)
                if decoded.complete {
                    facts[key] = .value(value)
                } else if key == "AXSheets", !decoded.elements.isEmpty {
                    // These are prior positive edges, never a complete slot.
                    // The caller still has to read the ordinary declaration.
                    partialSheets(decoded.elements)
                } else if type == AXValueGetTypeID() {
                    // An absent declaration in the helper is not a proof of
                    // absence at the later, independent boundary query.
                    let slot = unsafeDowncast(value, to: AXValue.self)
                    var error = AXError.failure
                    if AXValueGetType(slot) == .axError, AXValueGetValue(slot, .axError, &error),
                        error == .attributeUnsupported || error == .noValue
                    {
                        facts[key] = .result(error, nil)
                    }
                }
            default: break
            }
        }
        return facts
    }

    var trusted: () -> Bool = { AXIsProcessTrusted() }
    var application: (pid_t) -> AXUIElement = { pid in
        let root = AXUIElementCreateApplication(pid)
        AXMessaging.configure(root)
        return root
    }
    var attribute: (AXUIElement, String) -> CFTypeRef?
    var batch: ((AXUIElement, [String]) -> (AXError, CFArray?))? = nil
    var peerQuery: AXPeerRead.Query? = nil
    var configureMessaging: (AXUIElement, Float) -> AXError = AXMessaging.configure
    var read: (AXUIElement, String) -> AXRead<CFTypeRef> = { AXAccess.read($0, $1) }
    var element: (AXUIElement, String) -> AXUIElement? = { AXAccess.element($0, $1) }
    var pid: (AXUIElement) -> (AXError, pid_t) = { element in
        var pid: pid_t = 0
        let status = AXUIElementGetPid(element, &pid)
        return (status, pid)
    }
    var inputWindow: (pid_t, NativeWindowsReadObserver?, NativeWindowQueryTiming?, NativeWindowRoleSamples)
        -> AXUIElement? = { WindowGeometry.inputWindow(pid: $0, onWindowsRead: $1, queryTiming: $2, roles: $3) }
    var presentedWindow: (AXUIElement, pid_t, NativeWindowQueryTiming?, NativeWindowRoleSamples) -> AXUIElement = {
        WindowGeometry.presentedWindow($0, pid: $1, queryTiming: $2, roles: $3)
    }
    var hint: (AXUIElement, NativeWindowQueryTiming?) -> WindowSelection.Hint? = {
        WindowGeometry.hint($0, onWindowsRead: nil, queryTiming: $1)
    }
    var nativeID: (AXUIElement) -> CGWindowID? = { BackgroundEvents.nativeWindowID($0) }
    var relations = AXRelationReader.API()
}
