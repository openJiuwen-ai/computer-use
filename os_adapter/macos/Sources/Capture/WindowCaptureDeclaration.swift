// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// A WindowServer/ScreenCaptureKit row may survive closure and still return
/// pixels. Recheck application window membership only if a capture previously
/// had exact AX declaration evidence and now targets an offscreen window.
@MainActor enum WindowCaptureDeclaration {
    static func requireCurrent(
        _ id: CGWindowID, target: AXUIElement, onScreen: Bool?, hidden: Bool,
        readWindows: () -> AXRead<CFTypeRef>, readMinimized: () -> AXRead<CFTypeRef>,
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
    ) throws {
        guard onScreen == false, !hidden,
            case .value(let raw) = readWindows(), let windows = NativeWindowDeclarationCapture.completeElements(raw),
            !windows.contains(where: { CFEqual($0, target) })
        else { return }

        // A newer AX proxy may represent the exact same physical window.
        // An unresolved identity or an expired cross-process check is unknown.
        let deadline = ProcessInfo.processInfo.systemUptime + 0.05
        for window in windows {
            try RequestDiagnostics.checkCancellation()
            guard ProcessInfo.processInfo.systemUptime < deadline, let current = nativeID(window), current != id else {
                return
            }
        }

        switch readMinimized() {
        case .invalid: break
        case .value(let value) where value as? Bool == false: break
        default: return
        }
        throw DriverError(
            "the offscreen screenshot target is no longer in its application's window declaration",
            code: .observationIncomplete)
    }
}
