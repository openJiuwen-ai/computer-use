// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY/RESOURCE: collect the fixed window image through the original capture owner.
@MainActor enum CollectNativeWindowPixelsPass {
    static func run(
        _ request: NativeCaptureRequest, scopes: NativeScopeResolver, catalogue: WindowCataloguePreparation?,
        checkDelivery: @MainActor () throws -> Void
    ) async throws -> NativeCapturedWindow {
        let binding = try scopes.windowTarget(request.target)
        let result = try await scopes.captures.capture(
            binding: binding, maxDimension: request.maxDimension, retainedCaptures: request.retainedCaptures,
            visualText: request.visualText, visualTextConfidence: request.visualTextConfidence,
            pixelSource: request.pixelSource,
            confirmRetainedWindow: request.confirmRetainedWindow, catalogue: catalogue,
            windowFrame: request.windowFrame, checkDelivery: checkDelivery)
        return NativeCapturedWindow(binding: binding, result: result)
    }
}
