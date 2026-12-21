// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
@preconcurrency import ScreenCaptureKit

/// A fixed window can outlive ScreenCaptureKit's catalogue catching up with
/// a modal/layout transition. Other errors are not automatically retries.
struct WindowCapturePending: ClassifiedFailure, CustomStringConvertible {
    enum Catalogue: Equatable {
        case noDrawableGeometry
        case missingCandidate
        case geometryMismatch(expected: CGRect, candidate: CGRect)
    }
    let description: String
    var catalogue: Catalogue? = nil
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
    @TaskLocal static var catalogueDeadline: TimeInterval?

    /// Bound only admission to a fixed window. After selection, pixels and
    /// sharing keep their original lifetime. A cancelled late enumeration
    /// checks cancellation before publishing a mapping or touching a stream.
    static func selecting<Value: Sendable>(
        until deadline: TimeInterval?,
        attempt: @escaping @MainActor (@MainActor () -> Void) async throws -> Value
    ) async throws -> Value {
        guard let deadline else { return try await attempt({}) }
        try Task.checkCancellation()
        let remaining = deadline - ProcessInfo.processInfo.systemUptime
        let stalled = DriverError("no window capture catalogue progress within 1 second", code: .observationIncomplete)
        guard remaining > 0 else { throw stalled }
        let (selection, signal) = AsyncThrowingStream<Void, Error>.makeStream()
        var selected = false
        let work = Task { @MainActor in
            defer { signal.finish() }
            try Task.checkCancellation()
            return try await attempt {
                selected = true
                signal.finish()
            }
        }
        let timer = Task {
            try await Task.sleep(for: .seconds(remaining))
            signal.finish(throwing: stalled)
        }
        defer { timer.cancel() }
        do {
            var iterator = selection.makeAsyncIterator()
            _ = try await iterator.next()
            try Task.checkCancellation()
            return try await withTaskCancellationHandler { try await work.value } onCancel: { work.cancel() }
        } catch {
            work.cancel()
            if selected { _ = await work.result }
            throw error
        }
    }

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

    /// Only a change in the fixed window’s catalogue evidence extends its stall deadline.
    static func run<Value>(
        maximumAttempts: Int, check: () throws -> Void, validateOriginalScope: () throws -> Void,
        permits: (Error) -> Bool, onRetry: (Error, Int) -> Void = { _, _ in },
        sharing: WindowSharing? = nil, clock: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        attempt: @MainActor () async throws -> Value
    ) async throws -> Value {
        var attempts = 0
        var lastCatalogue: WindowCapturePending.Catalogue?
        var lastProgress = clock()
        while true {
            try check()
            attempts += 1
            do {
                // A late interruption at sharing commit belongs to the same
                // image attempt and can only retry under its existing scope.
                // The initial enumeration of a drawable window retains the caller's
                // budget. Bound subsequent probes once the missing mapping is observed.
                let deadline = lastCatalogue == nil ? nil : lastProgress + 1
                return try await $catalogueDeadline.withValue(deadline) {
                    if let sharing { return try await sharing.withCapture(attempt) }
                    return try await attempt()
                }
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
                if let catalogue = (error as? WindowCapturePending)?.catalogue {
                    let now = clock()
                    if let previous = lastCatalogue, previous != catalogue { lastProgress = now }
                    lastCatalogue = catalogue
                    guard now - lastProgress < 1 else { throw error }
                } else {
                    // Stream admission and pixels have their own recovery contract.
                    lastCatalogue = nil
                    lastProgress = clock()
                }
                try validateOriginalScope()
                try check()
                onRetry(error, attempts)
            }
        }
    }
}
