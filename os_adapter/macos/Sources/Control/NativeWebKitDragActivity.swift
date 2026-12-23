// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

extension NativePointerRecipient {
    /// WebContent can discard a covered drag's first down even though the
    /// host reports a key window. A window notification alone does not engage
    /// the document. Prepare its inactive presenter before any pointer event.
    /// The ordinary addressed gesture remains available without this proof.
    @discardableResult func prepareWebContentDrag(
        host: WindowGeometry.WindowMapping, activity: any NativeApplicationContextInput,
        check: @escaping @MainActor () throws -> Void, onPreparation: @escaping @MainActor (String) -> Void,
        onCleanupUnknown: @escaping @MainActor () -> Void,
        onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void,
        foreground: @escaping @MainActor () -> pid_t? = { NSWorkspace.shared.frontmostApplication?.processIdentifier },
        identify: (AXUIElement, pid_t) -> NativeProcessIdentity? = {
            NativeSelectedTextProviderQualification.sampleWebContentIdentity(element: $0, presenterPID: $1)?.process
        },
        stillCurrent: @escaping @MainActor (AXUIElement, NativeProcessIdentity) -> Bool = {
            BackgroundEvents.accessibilityProcessID($0) == $1.pid && NativeProcessIdentity.read($1.pid) == $1
        }
    ) async throws -> Bool {
        guard let area = forwardedWebArea, eventWindow.id == host.id, presenter == host.pid,
              let front = foreground(), front != host.pid,
              let process = identify(area.element, host.pid), process.pid == area.pid else { return false }

        var posted = false
        do {
            _ = try await activity.prepare(
                requirement: .activeWhenKnownInactive, check: {
                    try check()
                    guard posted || (foreground() == front && stillCurrent(area.element, process)) else {
                        throw NativePreparationUnavailable(description: "drag activity receiver changed")
                    }
                }, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown,
                onNativePreparation: { effect in
                    if effect.kind == .focusNotification, effect.phase == .willSend { posted = true }
                    onNativePreparation(effect)
                })
        } catch is NativePreparationUnavailable where !posted {
            try check()
        }
        return posted
    }
}
