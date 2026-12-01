// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics

/// Tracks the size configured on one ScreenCaptureKit stream independently
/// of the read that requests the configuration change.
@MainActor final class PickerStreamConfiguration {
    private var size: CGSize?

    init(width: Int, height: Int) { size = CGSize(width: width, height: height) }

    func ensure(
        width: Int, height: Int, prepare: () throws -> Void, update: () async throws -> Void,
        validate: () throws -> Void
    ) async throws {
        let requested = CGSize(width: width, height: height)
        guard size != requested else { return }
        try prepare()
        // An unacknowledged native update leaves the stream's size unknown.
        size = nil
        try await update()
        // Native configuration is independent of this read's delivery outcome.
        size = requested
        try validate()
    }
}
