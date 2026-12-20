// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// One optional focus effect per replacement, even if inspection offers
/// another editor primitive. No requested text has been dispatched here.
@MainActor final class NativeSearchFieldPress {
    private(set) var attempted = false

    enum Result { case ready, skipped, observe }

    func prepare(
        _ probe: NativeReceiverFocusProbe, target: BackgroundTarget, wait: NativeReceiverWait,
        observeUntil: inout TimeInterval, verify: @MainActor () throws -> Bool,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void
    ) async throws -> NativeReceiverWait.Outcome {
        guard !attempted, !target.isForeground, let context = try probe.searchContext() else { return .unchanged }
        let observation = try await wait.observeHandoff(until: observeUntil, unchanged: probe.unchanged, verify: verify)
        guard observation == .unchanged else { return observation }

        func sameReceiver() throws -> Bool { try probe.unchanged() == true && !target.isForeground }
        let result = try await NativeForegroundRestorationScope.perform(
            target: target, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown
        ) {
            try perform(
                verify: verify, eligible: sameReceiver, onPreparation: onPreparation,
                invoke: { send in
                    // Diagnostics can take another snapshot before the call.
                    // A late receiver change or edited query cancels this press.
                    AXMessaging.performAction(
                        allowCall: { (try? probe.searchContext()) == context && (try? sameReceiver()) == true },
                        probe.field, kAXPressAction as CFString, onCall: send)
                })
        }
        switch result {
        case .ready: return .ready
        case .skipped:
            if try verify() { return .ready }
            return try probe.unchanged() == true ? .unchanged : .unavailable
        case .observe:
            let sent = wait.now()
            observeUntil = sent + NativeReceiverWait.pressWindow
            let (result, end) = try await wait.poll(unchanged: probe.unchanged, verify: verify)
            guard result == .unchanged else { return result }
            let followUp = try await wait.observeHandoff(until: end, unchanged: probe.unchanged, verify: verify)
            if followUp == .ready { return .ready }
            return try verify() ? .ready : followUp
        }
    }

    func perform(
        verify: () throws -> Bool, eligible: () throws -> Bool, onPreparation: @escaping @MainActor (String) -> Void,
        invoke: (_ willSend: () -> Void) -> AXError
    ) throws -> Result {
        guard !attempted else { return .skipped }
        if try verify() { return .ready }
        guard try eligible() else { return .skipped }
        try RequestDiagnostics.checkCancellation()
        let detail = "native search field focus via AXPress"
        let status = invoke {
            attempted = true
            onPreparation(detail)
            NativeForegroundRestorationScope.current?.record(
                .init(kind: .receiverFocus, phase: .willSend, detail: detail, window: nil))
        }
        guard attempted else { return .skipped }
        NativeForegroundRestorationScope.current?.record(
            .init(kind: .receiverFocus, phase: .returned, detail: detail, window: nil))
        if status != .success { onPreparation("\(detail) returned AXError \(status.rawValue)") }
        // The provider may have acted even if its reply was lost. Never
        // submit another press or infer readiness from the return code.
        return status == .actionUnsupported || status == .notImplemented ? .skipped : .observe
    }
}

/// The content hierarchy and advertised actions qualify a semantic press
/// only. They say nothing about how quickly an editor should respond.
extension NativeReceiverFocusProbe {
    /// Evidence for one optional shortcut, never a condition on the edit.
    /// A change during the wait must not turn into an early second effect.
    struct SearchContext: Equatable {
        let group: AXUIElement
        let popover: AXUIElement?
        let value: String
        let selection: NSRange?
    }

    private static func selection(_ raw: CFTypeRef?, in text: String) -> NSRange? {
        var range = CFRange()
        guard let raw, CFGetTypeID(raw) == AXValueGetTypeID(),
            AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cfRange, &range), range.location >= 0,
            range.length >= 0, range.location <= text.utf16.count, range.length <= text.utf16.count - range.location
        else { return nil }
        return NSRange(location: range.location, length: range.length)
    }

    func searchContext(
        read: (AXUIElement, String) throws -> CFTypeRef?, actions: (AXUIElement) throws -> [String]?,
        rangeWritable: (AXUIElement) throws -> Bool?
    ) rethrows -> SearchContext? {
        guard try read(field, kAXRoleAttribute) as? String == kAXTextFieldRole,
            try read(field, kAXSubroleAttribute) as? String == "AXSearchField",
            try read(previous, kAXRoleAttribute) as? String == kAXGroupRole,
            try AXAccess.enabledValue(read(field, kAXEnabledAttribute)) == true,
            try read(root, kAXFrontmostAttribute) as? Bool == true, let declared = try actions(field),
            declared.contains(kAXPressAction), try read(field, "AXProtectedContent") as? Bool != true,
            let value = try read(field, kAXValueAttribute) as? String
        else { return nil }
        // Existing text can belong to a pressable result. Require the editable
        // bridge for that case, preserving the original empty search action.
        var selection: NSRange?
        if !value.isEmpty {
            guard declared.contains(kAXCancelAction), try rangeWritable(field) == true else { return nil }
            selection = try Self.selection(read(field, kAXSelectedTextRangeAttribute), in: value)
        }

        func parent(_ node: AXUIElement) throws -> AXUIElement? {
            guard let raw = try read(node, kAXParentAttribute), CFGetTypeID(raw) == AXUIElementGetTypeID(),
                !CFEqual(node, raw)
            else { return nil }
            return unsafeDowncast(raw, to: AXUIElement.self)
        }

        func group(_ start: AXUIElement) throws -> AXUIElement? {
            var node = start
            for _ in 0..<16 {
                guard !CFEqual(node, window) else { return nil }
                if try read(node, kAXSubroleAttribute) as? String == "iOSContentGroup" { return node }
                guard let next = try parent(node) else { return nil }
                node = next
            }
            return nil
        }
        guard let source = try group(previous), let target = try group(field) else { return nil }
        if CFEqual(source, target) {
            return SearchContext(group: target, popover: nil, value: value, selection: selection)
        }

        // Selecting a result can leave the popover's own content root
        // focused. Only return to the main search field of its direct host.
        guard !value.isEmpty, CFEqual(previous, source), let popover = try parent(source),
            try read(popover, kAXRoleAttribute) as? String == "AXPopover",
            try read(popover, kAXModalAttribute) as? Bool != true, try parent(popover) == window,
            try parent(target) == window, try read(source, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
            try read(field, kAXWindowAttribute).map({ CFEqual($0, window) }) == true
        else { return nil }
        return SearchContext(group: target, popover: popover, value: value, selection: selection)
    }

    func searchContext() throws -> SearchContext? {
        let end = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.1)
        return try searchContext(
            read: { node, name in try AXMessaging.read(node, until: end) { AXAccess.read(node, name).value } },
            actions: { node in
                try AXMessaging.read(node, until: end) {
                    var raw: CFArray?
                    guard AXUIElementCopyActionNames(node, &raw) == .success else { return nil }
                    return raw as? [String]
                }
            },
            rangeWritable: { node in
                try AXMessaging.read(node, until: end) { AXAccess.writable(node, kAXSelectedTextRangeAttribute).value }
            })
    }
}
