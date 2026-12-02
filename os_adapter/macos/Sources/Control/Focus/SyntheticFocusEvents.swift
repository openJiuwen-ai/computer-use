// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import AppKitFocusEvent

/// Process-addressed notifications observed in SkyComputerUseService 26.1013.1001501.
/// These prepare AppKit's local state without requesting global activation.
enum SyntheticFocusEvents {
    // Read once per driver. A configuration change cannot interrupt a paired gesture.
    static let compatibilityEnabled = ProcessInfo.processInfo.environment["COMPUTER_USE_MACOS_BACKGROUND_COMPATIBILITY"] != "0"

    /// Public event construction, with independently observed AppKit delivery.
    /// Posting is not proof that the application consumed the notification.
    static func applicationActivation(window: CGWindowID? = nil) -> CGEvent? {
        applicationEvent(.applicationActivated, window: window)
    }

    static func applicationDeactivation() -> CGEvent? { applicationEvent(.applicationDeactivated, window: nil) }

    private static func applicationEvent(_ subtype: NSEvent.EventSubtype, window: CGWindowID?) -> CGEvent? {
        guard compatibilityEnabled,
            let event = NSEvent.otherEvent(
                with: .appKitDefined, location: .zero, modifierFlags: window == nil ? [] : [.control, .option],
                timestamp: 0, windowNumber: Int(window ?? 0), context: nil,
                subtype: subtype.rawValue, data1: 0, data2: 0)?.cgEvent
        else { return nil }
        event.timestamp = DispatchTime.now().uptimeNanoseconds
        return event
    }

    static func keyFocus() throws -> CGEvent {
        try keyFocus(make: CUCreateKeyFocusNotification)
    }

    static func keyFocus(make: () -> CGEvent?) throws -> CGEvent {
        guard compatibilityEnabled, let event = make() else {
            throw NativePreparationUnavailable(description: "process focus notification is unavailable")
        }
        return event
    }
}
