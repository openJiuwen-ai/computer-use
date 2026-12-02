// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// PREPARE: select and confirm one original standard-document receiver. The
/// parent owns optional process activity and dispatch.
@MainActor enum NativeDocumentActionPreparationPipeline {
    static func run(
        _ unit: any NativeActionDocumentInput,
        check: () throws -> Void, onPreparation: (String) -> Void,
        onNativePreparation: (NativePreparationEffect) -> Void, onWait: (NativePreparationWait) -> Void
    ) async throws {
        func record(_ event: NativePreparationEffect) {
            NativeForegroundRestorationScope.current?.record(event)
            onNativePreparation(event)
        }
        try check()
        let focus = try unit.focus()
        try check()
        // A retained obligation may already be satisfied by local activity or
        // the user. Only select the original document if that is still necessary.
        if focus == .target { return }
        try PrepareActionDocumentContextPass.run(
            unit, check: check, onPreparation: onPreparation, onNativePreparation: record)
        try await ConfirmActionDocumentContextPass.run(unit, check: check, onWait: onWait)
    }
}
