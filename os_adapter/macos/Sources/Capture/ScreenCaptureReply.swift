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

    /// A system start can finish after the bounded request. Retain each
    /// submitted stream until transfer, definitive failure or a confirmed stop.
    @MainActor final class Starts {
        @MainActor private final class Pending {
            let stream: SCStream
            let onEnd: @MainActor () -> Void
            var started = false
            var stopping: Task<Void, Error>?

            init(_ stream: SCStream, onEnd: @escaping @MainActor () -> Void) {
                self.stream = stream
                self.onEnd = onEnd
            }
        }

        private var pending = [ObjectIdentifier: Pending]()
        private var closing = false
        var isEmpty: Bool { pending.isEmpty }

        func start(
            _ target: any WindowSharingStream,
            onLateFailure: @escaping @MainActor (NSError) async -> Void = { _ in },
            onEnd: @escaping @MainActor () -> Void = {}
        ) async throws {
            guard let stream = target as? SCStream else { return try await target.startCapture() }
            let item = Pending(stream, onEnd: onEnd)
            let id = ObjectIdentifier(stream)
            // Deliver the entire native outcome to the original wait lock.
            // A main-actor hop before reply could let a later cancellation
            // erase a user stop that ScreenCaptureKit had already reported.
            let result: Result<Void, Error> = try await collect(onLateSuccess: { result in
                Task { @MainActor in await self.settle(item, result, onLateFailure: onLateFailure) }
            }) { reply in
                pending[id] = item
                stream.startCapture { error in
                    reply(error.map { .failure($0) } ?? .success(()), nil)
                }
            }
            if pending[id] === item { pending.removeValue(forKey: id) }
            try result.get()
        }

        private func settle(
            _ item: Pending, _ result: Result<Void, Error>, onLateFailure: @MainActor (NSError) async -> Void
        ) async {
            guard pending[ObjectIdentifier(item.stream)] === item else { return }
            if case .failure(let error) = result {
                let failure = error as NSError
                diagnose(["kind": "late_stream_start_failed", "domain": failure.domain, "code": failure.code])
                ended(item.stream)
                await onLateFailure(failure)
                return
            }
            item.started = true
            let disconnected = closing
            do { try await retire(item) }
            catch {
                let failure = error as NSError
                diagnose(["kind": "late_stream_stop_failed", "domain": failure.domain, "code": failure.code])
                // If EOF preceded the actual start, teardown could not
                // make its own attempt and no peer remains to retry.
                if disconnected { try? await retire(item) }
            }
        }

        @discardableResult func ended(_ stream: any WindowSharingStream) -> Bool {
            guard let item = pending.removeValue(forKey: ObjectIdentifier(stream)) else { return false }
            item.onEnd()
            return true
        }

        func stop(_ stream: any WindowSharingStream) async throws {
            if let item = pending[ObjectIdentifier(stream)] { try await retire(item) }
        }

        private func retire(_ item: Pending) async throws {
            let id = ObjectIdentifier(item.stream)
            guard pending[id] === item else { return }
            guard item.started else {
                throw DriverError("capture stream start remains unconfirmed", code: .desktopUnavailable)
            }
            if let task = item.stopping { return try await task.value }
            let task = Task { @MainActor in
                guard pending[id] === item else { return }
                defer { item.stopping = nil }
                try await ScreenCaptureReply.stopOwned(item.stream)
                if pending[id] === item { ended(item.stream) }
            }
            item.stopping = task
            try await task.value
        }

        func finish() async -> Bool {
            closing = true
            let ready = pending.values.filter(\.started)
            for item in ready {
                _ = await item.stopping?.result
                try? await retire(item)
            }
            return isEmpty
        }
    }

    static func stopOwned(_ stream: any WindowSharingStream) async throws {
        do { try await stop(stream) }
        catch let error as NSError where error.domain == SCStreamErrorDomain
            && error.code == SCStreamError.Code.attemptToStopStreamState.rawValue {
            // Only a stop on this exact, confirmed native start can use this evidence.
            diagnose(["kind": "visibility_stream_already_stopped", "domain": error.domain, "code": error.code])
        }
    }

    static func update(_ stream: SCStream, filter: SCContentFilter) async throws {
        let _: Bool = try await collect { reply in
            stream.updateContentFilter(filter) { error in reply(error == nil ? true : nil, error) }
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
