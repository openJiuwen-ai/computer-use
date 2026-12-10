// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
@preconcurrency import ScreenCaptureKit

/// A recording-service interruption can dispose of its reply block without invoking it.
/// Own the continuation outside that block so expiry or cancellation can still finish the wait.
@MainActor enum CaptureReply {
    private struct Delivery<Value>: @unchecked Sendable {
        // ScreenCaptureKit delivers its read-only catalogue or image on a private queue.
        // The payload is inspected only after handoff to the caller's MainActor.
        let value: Value
    }

    private final class Wait<Value>: @unchecked Sendable {
        private let lock = NSLock()
        private var continuation: CheckedContinuation<Delivery<Value>, Error>?
        private var finished = false

        func install(_ value: CheckedContinuation<Delivery<Value>, Error>) -> Bool {
            lock.withLock {
                guard !finished else { return false }
                continuation = value
                return true
            }
        }

        @discardableResult func finish(_ result: Result<Delivery<Value>, Error>) -> Bool {
            let waiting = lock.withLock {
                finished = true
                defer { continuation = nil }
                return continuation
            }
            waiting?.resume(with: result)
            return waiting != nil
        }
    }

    static func wait<Value>(
        until deadline: TimeInterval,
        onLateSuccess: (@Sendable (Value) -> Void)? = nil,
        _ submit: (@escaping @Sendable (Value?, Error?) -> Void) -> Void
    ) async throws -> Value {
        try Task.checkCancellation()
        let delay = deadline - ProcessInfo.processInfo.systemUptime
        guard delay > 0 else { throw RequestDeadlineExceeded() }
        let wait = Wait<Value>()
        let timer = Task {
            do { try await Task.sleep(for: .seconds(delay)) } catch { return }
            wait.finish(.failure(RequestDeadlineExceeded()))
        }
        defer { timer.cancel() }
        let delivery: Delivery<Value> = try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { reply in
                guard wait.install(reply) else { reply.resume(throwing: CancellationError()); return }
                submit { value, error in
                    if let error { wait.finish(.failure(error)) }
                    else if let value {
                        if !wait.finish(.success(Delivery(value: value))) { onLateSuccess?(value) }
                    } else {
                        wait.finish(.failure(DriverError("screen capture returned an empty reply")))
                    }
                }
            }
        } onCancel: {
            wait.finish(.failure(CancellationError()))
        }
        return delivery.value
    }

}

@MainActor enum ScreenCaptureReply {
    private static func collect<Value>(
        onLateSuccess: (@Sendable (Value) -> Void)? = nil,
        _ submit: (@escaping @Sendable (Value?, Error?) -> Void) -> Void
    ) async throws -> Value {
        let deadline = min(RequestDiagnostics.observationBudget?.collectionDeadline ?? .infinity,
                           RequestDiagnostics.deadline ?? ProcessInfo.processInfo.systemUptime + 30)
        do { return try await CaptureReply.wait(until: deadline, onLateSuccess: onLateSuccess, submit) }
        catch is RequestDeadlineExceeded {
            try RequestDiagnostics.checkObservationBudget()
            throw RequestDeadlineExceeded()
        }
    }

    static func catalogue(_ excludingDesktop: Bool, onScreenWindowsOnly: Bool) async throws -> SCShareableContent {
        try await collect { reply in
            SCShareableContent.getExcludingDesktopWindows(excludingDesktop, onScreenWindowsOnly: onScreenWindowsOnly,
                                                          completionHandler: reply)
        }
    }

    static func image(contentFilter: SCContentFilter, configuration: SCStreamConfiguration) async throws -> CGImage {
        try await collect { reply in
            SCScreenshotManager.captureImage(contentFilter: contentFilter, configuration: configuration,
                                             completionHandler: reply)
        }
    }

    static func start(_ target: any WindowSharingStream) async throws {
        guard let stream = target as? SCStream else { return try await target.startCapture() }
        let _: Bool = try await collect(onLateSuccess: { _ in
            // The start completed after its owner retired. Release that exact stream.
            stream.stopCapture { _ in }
        }) { reply in
            stream.startCapture { error in reply(error == nil ? true : nil, error) }
        }
    }

    static func stop(_ target: any WindowSharingStream) async throws {
        guard let stream = target as? SCStream else { return try await target.stopCapture() }
        // Begin cleanup even if the original read has expired. Reporting an unconfirmed stop
        // leaves stream ownership with WindowSharing until teardown.
        let _: Bool = try await CaptureReply.wait(until: ProcessInfo.processInfo.systemUptime + 1) { reply in
            stream.stopCapture { error in reply(error == nil ? true : nil, error) }
        }
    }
}
