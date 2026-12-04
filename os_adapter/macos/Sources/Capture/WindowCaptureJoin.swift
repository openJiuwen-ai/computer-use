// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// A shared-desktop window screenshot joins its pixels and user-stop indicator.
///
/// A dedicated-desktop screenshot retains only the pixels: a per-window
/// ScreenCaptureKit indicator can cover the original window's controls.
@MainActor enum WindowCaptureJoin {
    private enum Result<Value: Sendable>: Sendable {
        case sharingReady
        case pixels(Value)
    }
    static func run<Value: Sendable>(
        retainWindowIndicator: Bool,
        check: @MainActor @Sendable @escaping () throws -> Void,
        include: @MainActor @Sendable @escaping () async throws -> Void,
        pixels: @MainActor @Sendable @escaping () async throws -> Value
    ) async throws -> Value {
        try RequestDiagnostics.checkObservationBudget()
        try check()
        let image = try await withThrowingTaskGroup(of: Result<Value>.self) { group in
            if retainWindowIndicator {
                group.addTask {
                    try RequestDiagnostics.checkObservationBudget()
                    try await check()
                    try await include()
                    try RequestDiagnostics.checkCancellation()
                    try await check()
                    return .sharingReady
                }
            }
            group.addTask {
                try RequestDiagnostics.checkObservationBudget()
                try await check()
                let image = try await pixels()
                try RequestDiagnostics.checkCancellation()
                try await check()
                return .pixels(image)
            }
            var image: Value?
            var failure: Error?
            while let result = await group.nextResult() {
                switch result {
                case .success(.pixels(let value)): image = value
                case .success(.sharingReady): break
                case .failure(let error):
                    if let earlier = failure {
                        // An unfinished native request can still report a real
                        // refusal after cancellation. Keep it over a transient
                        // error or the image-only cutoff.
                        if WindowCaptureRetry.refusalOutranks(earlier),
                           WindowCaptureRefused.systemResponse(error) != nil {
                            failure = error
                        }
                    } else {
                        failure = error
                        group.cancelAll()
                    }
                }
            }
            if let failure { throw failure }
            return image!
        }
        try RequestDiagnostics.checkCancellation()
        try check()
        return image
    }
}
