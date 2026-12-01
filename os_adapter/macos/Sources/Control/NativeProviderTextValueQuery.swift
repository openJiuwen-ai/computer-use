// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import ApplicationServices

/// QUERY-only provider adapter. No tree discovery, preparation or setter. Each
/// call proves the original object through its live parent chain and current
/// range bounds; there is no cross-call capability cache or foreground need.
@MainActor enum NativeProviderTextValueQuery {
    typealias Evidence = NativeProviderTextValueEvidence

    private static func string(_ element: AXUIElement, _ key: String) -> String? {
        guard let value = AXAccess.read(element, key).value, CFGetTypeID(value) == CFStringGetTypeID() else {
            return nil
        }
        return value as? String
    }
    private static func boolean(_ element: AXUIElement, _ key: String) -> Evidence.OptionalAttribute<Bool> {
        switch AXAccess.read(element, key) {
        case .value(let value):
            guard CFGetTypeID(value) == CFBooleanGetTypeID(), let boolean = value as? Bool else { return .unknown }
            return .value(boolean)
        case .unsupported, .unavailable(.noValue): return .absent
        default: return .unknown
        }
    }
    private static func publicPID(_ element: AXUIElement) -> pid_t? {
        var pid: pid_t = 0
        return AXUIElementGetPid(element, &pid) == .success && pid > 0 ? pid : nil
    }

    private static func nativeTextNode(_ element: AXUIElement, id: String, value: String) -> Int32? {
        func parameter(_ key: String, _ argument: CFTypeRef) -> CFTypeRef? {
            var result: CFTypeRef?
            let status = AXUIElementCopyParameterizedAttributeValue(element, key as CFString, argument, &result)
            return status == .success ? result : nil
        }
        guard let rawRange = parameter("AXTextMarkerRangeForUIElement", element),
            CFGetTypeID(rawRange) == AXTextMarkerRangeGetTypeID() else { return nil }
        let start = AXTextMarkerRangeCopyStartMarker(unsafeDowncast(rawRange, to: AXTextMarkerRange.self))
        guard let rawOwner = parameter("AXUIElementForTextMarker", start),
            CFGetTypeID(rawOwner) == AXUIElementGetTypeID(), CFEqual(rawOwner, element),
            string(unsafeDowncast(rawOwner, to: AXUIElement.self), "ChromeAXNodeId") == id,
            let raw = parameter("AXTextMarkerNodeDebugDescription", start), CFGetTypeID(raw) == CFStringGetTypeID(),
            let description = raw as? String
        else { return nil }
        let domID = string(element, "AXDOMIdentifier")
        let classes = AXAccess.read(element, "AXDOMClassList").value as? [String]
        let names = [string(element, kAXTitleAttribute), string(element, kAXDescriptionAttribute)].compactMap { $0 }
        return Evidence.nativeTextNode(description: description, providerNodeID: id, domID: domID, classes: classes, names: names, value: value)
    }

    static func sample(
        element: AXUIElement, originalWindow: () throws -> AXUIElement?, presenterPID: pid_t, role: String?,
        subrole: Evidence.OptionalAttribute<String>, valueWritable: Bool?
    ) throws -> Evidence.Facts? {
        guard let role, Evidence.FieldKind(rawValue: role) != nil, valueWritable == true else { return nil }
        switch subrole {
        case .absent, .value(""): break
        default: return nil
        }
        try RequestDiagnostics.checkCancellation()
        // Ordinary native controls must not inherit Web ancestry/geometry
        // prerequisites merely because their old property offer is sampled.
        guard let providerNode = string(element, "ChromeAXNodeId"), Evidence.nodeID(providerNode) != nil else {
            return nil
        }
        guard let value = string(element, kAXValueAttribute),
            let originalWindow = try NativeFixedInputWindow.available(originalWindow),
            string(originalWindow, kAXRoleAttribute) == kAXWindowRole,
            let windowID = BackgroundEvents.nativeWindowID(originalWindow), windowID != 0,
            publicPID(originalWindow) == presenterPID, publicPID(element) == presenterPID,
            BackgroundEvents.accessibilityProcessID(element) == presenterPID,
            BackgroundEvents.nativeWindowID(element) == windowID
        else { return nil }
        // The probe must span a real scalar, including both UTF-16 units for a non-BMP character.
        let rangeLength = value.unicodeScalars.first.map { String($0).utf16.count } ?? 0
        var cursor = element, seen = [AXUIElement](), area: AXUIElement?
        var reachedWindow = false, ambiguousWebArea = false
        for _ in 0..<24 {
            try RequestDiagnostics.checkCancellation()
            guard !seen.contains(where: { CFEqual($0, cursor) }), publicPID(cursor) == presenterPID,
                let currentRole = string(cursor, kAXRoleAttribute)
            else { return nil }
            seen.append(cursor)
            if Evidence.reachesFixedWindow(
                sameProxy: CFEqual(cursor, originalWindow), role: currentRole,
                owner: publicPID(cursor), presenter: presenterPID,
                currentID: currentRole == kAXWindowRole ? BackgroundEvents.nativeWindowID(cursor) : nil,
                expectedID: windowID)
            {
                reachedWindow = true
                break
            }
            // No unrelated sheet/window/popover can be treated as a transparent
            // ancestor to the original document's atomic-field offer.
            if [kAXWindowRole, kAXSheetRole, "AXPopover"].contains(currentRole) { return nil }
            if currentRole == "AXWebArea" {
                if area != nil { ambiguousWebArea = true }
                area = cursor
            }
            guard let parent = AXAccess.element(cursor, kAXParentAttribute) else { return nil }
            cursor = parent
        }
        guard reachedWindow, !ambiguousWebArea, let area, BackgroundEvents.nativeWindowID(area) == windowID,
            BackgroundEvents.accessibilityProcessID(area) == presenterPID, let areaNode = string(area, "ChromeAXNodeId")
        else { return nil }
        try RequestDiagnostics.checkCancellation()
        var range = CFRange(location: 0, length: rangeLength)
        guard let argument = AXValueCreate(.cfRange, &range) else { return nil }
        var raw: CFTypeRef?
        let status = AXUIElementCopyParameterizedAttributeValue(
            element, kAXBoundsForRangeParameterizedAttribute as CFString, argument, &raw)
        let bounds: Evidence.Bounds
        if status != .success {
            bounds = .unavailable(status.rawValue)
        } else if let raw, CFGetTypeID(raw) == AXValueGetTypeID() {
            let typed = unsafeDowncast(raw, to: AXValue.self)
            var rect = CGRect.zero
            if AXValueGetType(typed) == .cgRect, AXValueGetValue(typed, .cgRect, &rect) {
                bounds = .rectangle(rect)
            } else {
                bounds = .malformed
            }
        } else {
            bounds = .malformed
        }
        let enabled: Bool?
        if case .value(let value) = boolean(element, kAXEnabledAttribute) { enabled = value } else { enabled = nil }
        var facts = Evidence.Facts(
            role: role, subrole: subrole, valueWritable: valueWritable, enabled: enabled,
            editable: boolean(element, "AXEditable"), valueUTF16Length: value.utf16.count, rangeLocation: 0,
            rangeLength: rangeLength, bounds: bounds,
            scope: Evidence.ScopeFacts(
                presenterPID: presenterPID, elementPublicPID: publicPID(element),
                elementActualPID: BackgroundEvents.accessibilityProcessID(element),
                windowPublicPID: publicPID(originalWindow), webAreaPublicPID: publicPID(area),
                webAreaActualPID: BackgroundEvents.accessibilityProcessID(area), originalWindowID: windowID,
                elementWindowID: BackgroundEvents.nativeWindowID(element),
                webAreaWindowID: BackgroundEvents.nativeWindowID(area), reachedOriginalWindow: reachedWindow,
                exactlyOneWebArea: !ambiguousWebArea, elementProviderNodeID: providerNode,
                webAreaProviderNodeID: areaNode))
        if Evidence.prove(facts) == nil, enabled == true {
            try RequestDiagnostics.checkCancellation()
            facts.nativeTextNode = nativeTextNode(element, id: providerNode, value: value)
        }
        try RequestDiagnostics.checkCancellation()
        return facts
    }

    static func waitForGeometry(
        _ pending: Evidence.Proof, activation: AccessibilityActivation
    ) async throws -> Bool {
        guard let process = NativeProcessIdentity.read(pending.presenterPID),
            let readyAt = activation.manualActivationReadyAt(process),
            let remaining = geometryWait(
                now: ProcessInfo.processInfo.systemUptime, readyAt: readyAt, deadline: RequestDiagnostics.deadline)
        else { return false }
        try RequestDiagnostics.checkCancellation()
        diagnose([
            "kind": "text_value_provider_settle", "pid": process.pid, "window": pending.windowID,
            "remainingMs": remaining * 1000,
        ])
        try await Task.sleep(for: .seconds(remaining))
        try RequestDiagnostics.checkCancellation()
        return NativeProcessIdentity.read(process.pid) == process
    }

    // Preserve the original operation's remaining preparation, input and
    // post-write observation budget even when refreshed geometry is absent.
    static func geometryWait(now: TimeInterval, readyAt: TimeInterval, deadline: TimeInterval?) -> TimeInterval? {
        guard let deadline, readyAt > now, deadline - readyAt >= 1.5 else { return nil }
        return readyAt - now
    }
}
