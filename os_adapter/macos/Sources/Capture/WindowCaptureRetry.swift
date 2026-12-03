// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
@preconcurrency import ScreenCaptureKit

/// A fixed window can outlive ScreenCaptureKit's catalogue catching up with
/// a modal/layout transition. Other errors are not automatically retries.
struct WindowCapturePending: ClassifiedFailure, CustomStringConvertible {
    let description: String
    var code: FailureCode { .observationIncomplete }
}

struct WindowCaptureRefused: ClassifiedFailure, CustomStringConvertible {
    let description: String
    var code: FailureCode { .desktopUnavailable }

    static func systemResponse(_ error: Error, detail: String? = nil) -> Self? {
        if let refusal = error as? Self { return refusal }
        let native = error as NSError
        guard native.domain == SCStreamErrorDomain,
              native.code == SCStreamError.Code.userDeclined.rawValue
                  || native.code == SCStreamError.Code.userStopped.rawValue
        else { return nil }
        return Self(description: detail ?? native.localizedDescription)
    }
}

@MainActor enum WindowCaptureRetry {
    static func permits(_ error: Error, originalWindowKnown: Bool) -> Bool {
        guard originalWindowKnown else { return false }
        if error is WindowCapturePending || error is CaptureConnectionLost { return true }
        let native = error as NSError
        guard native.domain == SCStreamErrorDomain else { return false }
        return [
            SCStreamError.Code.noWindowList.rawValue, SCStreamError.Code.noCaptureSource.rawValue,
            SCStreamError.Code.failedApplicationConnectionInterrupted.rawValue
        ].contains(native.code)
    }

    static func refusalOutranks(_ error: Error) -> Bool {
        error is ObservationBudgetExceeded || permits(error, originalWindowKnown: true)
    }

    /// Re-enumeration is the real asynchronous wait. The original scope and
    /// deadline remain authoritative; there is no new budget or fixed delay.
    static func run<Value>(
        maximumAttempts: Int, check: () throws -> Void, validateOriginalScope: () throws -> Void,
        permits: (Error) -> Bool, onRetry: (Error, Int) -> Void = { _, _ in },
        sharing: WindowSharing? = nil,
        attempt: @MainActor () async throws -> Value
    ) async throws -> Value {
        var attempts = 0
        while true {
            try check()
            attempts += 1
            do {
                // A late interruption at sharing commit belongs to the same
                // image attempt and can only retry under its existing scope.
                if let sharing { return try await sharing.withCapture(attempt) }
                return try await attempt()
            } catch {
                let refusal = WindowCaptureRefused.systemResponse(error)
                do { try check() }
                catch let cutoff as ObservationBudgetExceeded {
                    // The image cutoff prevents further collection. It does
                    // not replace a terminal result of the current attempt.
                    if let refusal { throw refusal }
                    if !permits(error) { throw error }
                    throw cutoff
                }
                if let refusal { throw refusal }
                guard attempts < maximumAttempts, permits(error) else { throw error }
                try validateOriginalScope()
                try check()
                onRetry(error, attempts)
            }
        }
    }
}
