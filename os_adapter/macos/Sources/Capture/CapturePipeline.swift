// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

@MainActor enum CapturePipeline {
    static func collect(_ raw: Any?, operation: (Any?) throws -> NativeOperation, scopes: NativeScopeResolver)
        async throws -> [String: Any]
    {
        let plan = try ResolveNativeCapturePass.run(raw, operation: operation)
        switch plan.request.kind {
        case .window:
            let captured = try await plan.operation.observeBeforePublication { checkDelivery in
                try scopes.sharing.checkAvailable()
                return try await CollectNativeWindowPixelsPass.run(
                    plan.request, scopes: scopes, catalogue: plan.operation.windowCatalogue, checkDelivery: checkDelivery)
            }
            if plan.request.confirmRetainedWindow { return captured.result }
            return RegisterNativeCapturePointerPass.run(captured, observe: scopes.observePointer)
        case .desktop:
            return try await plan.operation.observe {
                try scopes.sharing.checkAvailable()
                guard !scopes.sharing.pickerOnly else {
                    throw DriverError("window sharing does not authorize desktop capture", code: .unsupportedOperation)
                }
                return try await CollectNativeDesktopPixelsPass.run(plan.request, scopes: scopes)
            }
        }
    }
}
