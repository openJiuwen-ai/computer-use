// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// Activity sampling and final target reads can both service the app.
/// Validate this selection after both and configure the exact AX proxy
/// before marking either a range change or its separate text edit.
@MainActor enum NativeSelectionSetter {
    static func set(
        _ element: AXUIElement, attribute: String, value: CFTypeRef,
        check: @escaping @MainActor () throws -> Void, onDispatch: NativeUnitBoundary.Dispatch,
        configure: @escaping @MainActor (AXUIElement) -> AXError = { AXMessaging.configure($0) },
        invoke: @MainActor (AXUIElement, CFString, CFTypeRef) -> AXError = AXUIElementSetAttributeValue
    ) throws -> AXError {
        try RequestDiagnostics.checkCancellation()
        let key = attribute as CFString
        let activity = NativeInputActivity.beginAccessibility(element, mechanism: attribute, focus: false)
        do {
            try onDispatch {
                try check()
                let status = configure(element)
                guard status == .success else {
                    try RequestDiagnostics.checkCancellation()
                    throw NativeRouteUnavailable(
                        description: "The original selection could not be configured (AX \(status.rawValue)).")
                }
            }
        } catch {
            activity?.returned(nativeInvoked: false)
            throw error
        }
        let status = invoke(element, key, value)
        activity?.returned(status: Int(status.rawValue))
        return status
    }
}
