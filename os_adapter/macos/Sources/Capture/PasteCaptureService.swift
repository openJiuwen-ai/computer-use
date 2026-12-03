// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// The capture process owns the native stream until the exact client's preparation ends.
@MainActor final class PasteCaptureService {
    private final class Subscription {
        let id: String
        var start: Task<PasteVisibilityLease?, Error>?
        var lease: PasteVisibilityLease?
        init(_ id: String) { self.id = id }
    }

    private let sharing: WindowSharing
    private let sendEvent: ([String: Any]) -> Void
    private var subscription: Subscription?

    init(sharing: WindowSharing, sendEvent: @escaping ([String: Any]) -> Void) {
        self.sharing = sharing
        self.sendEvent = sendEvent
    }

    func call(_ method: String, _ params: [String: Any]) async throws -> [String: Any] {
        guard let id = params["id"] as? String, UUID(uuidString: id) != nil else {
            throw DriverError("invalid paste visibility subscription", code: .invalidRequest)
        }
        if method == "paste.stop" {
            guard let sub = subscription, sub.id == id else { return [:] }
            guard await stop(sub) else { throw DriverError("paste visibility stop is pending", code: .observationIncomplete) }
            return [:]
        }
        guard method == "paste.start", let fields = params["window"] as? [String: Any],
              let deadline = params["deadline"] as? TimeInterval, deadline.isFinite
        else { throw DriverError("invalid paste visibility request", code: .invalidRequest) }
        let window = try MediaWindowMapping.decode(fields)
        guard subscription == nil, let identity = NativeProcessIdentity.read(window.pid),
              identity.incarnation == params["incarnation"] as? String, identity.executable == params["executable"] as? String,
              let owner = NSRunningApplication(processIdentifier: window.pid)
        else { return ["ready": false] }
        let sub = Subscription(id)
        subscription = sub
        let start = Task { @MainActor [weak self, sharing, sendEvent, sub] in
            try await sharing.preparePasteVisibility(window, owner: owner, until: deadline, onInterruption: { [weak sub] error in
                if let sub, self?.subscription === sub { self?.subscription = nil }
                let failure = error as NSError
                sendEvent(["kind": "paste.ended", "id": id, "domain": failure.domain, "code": failure.code])
            }, onUnconfirmedStop: { sub.lease = $0 })
        }
        sub.start = start
        do {
            let ready = try await withTaskCancellationHandler {
                try await start.value
            } onCancel: { start.cancel() }
            sub.start = nil
            if let ready { sub.lease = ready }
            do { try RequestDiagnostics.checkCancellation() }
            catch { _ = await stop(sub); throw error }
            if sub.lease == nil, subscription === sub { subscription = nil }
            return ["ready": ready?.isActive == true && subscription === sub]
        } catch {
            sub.start = nil
            if sub.lease == nil, subscription === sub { subscription = nil }
            throw error
        }
    }

    private func stop(_ sub: Subscription) async -> Bool {
        if let start = sub.start, let ready = try? await start.value { sub.lease = ready }
        if let lease = sub.lease, !(await lease.stop()) { return false }
        if subscription === sub { subscription = nil }
        return true
    }

    @discardableResult func close() async -> Bool {
        guard let sub = subscription else { return true }
        return await stop(sub)
    }
}

/// A driver lease becomes active only after the capture service has observed a frame.
@MainActor final class RemotePasteVisibilityStream: WindowSharingStream {
    private let id = UUID().uuidString
    private let params: [String: Any]
    private let connection: CaptureWire
    private var ready = false
    private var ended = false

    private init(_ window: WindowGeometry.WindowMapping, owner: NativeProcessIdentity, deadline: TimeInterval,
                 connection: CaptureWire) {
        self.connection = connection
        params = ["id": id, "window": MediaWindowMapping.encode(window), "incarnation": owner.incarnation,
                  "executable": owner.executable, "deadline": deadline]
    }

    static func source(
        _ window: WindowGeometry.WindowMapping, owner: NativeProcessIdentity, deadline: TimeInterval,
        stopped: @escaping @MainActor @Sendable (Error) async -> Void
    ) async throws -> PasteVisibilityLease.Source? {
        let channel = CaptureServiceChannel.shared
        // Looking for the service has no stream to clean up. Publish the lease only once
        // its connection exists, so the optional preparation can expire cleanly during startup.
        guard let connection = try await channel.connectionForPreparation(until: deadline) else { return nil }
        let stream = RemotePasteVisibilityStream(window, owner: owner, deadline: deadline, connection: connection)
        channel.observe("paste.ended", owner: stream) { [weak stream] event in
            guard let stream, event["id"] as? String == stream.id, let domain = event["domain"] as? String,
                  let code = event["code"] as? Int else { return }
            stream.ended = true
            Task { await stopped(NSError(domain: domain, code: code)) }
        }
        channel.observe("disconnected", owner: stream) { [weak stream] _ in
            guard let stream else { return }
            stream.ended = true
            Task { await stopped(DriverError("paste visibility service disconnected", code: .observationIncomplete)) }
        }
        return .init(stream: stream, isReady: { stream.ready && !stream.ended }, invalidate: { stream.ready = false })
    }

    func startCapture() async throws {
        do {
            let result = try await CaptureServiceChannel.shared.call("paste.start", params, on: connection)
            guard result["ready"] as? Bool == true else {
                throw DriverError("paste visibility frame unavailable", code: .observationIncomplete)
            }
            ready = true
        } catch {
            try? await stopCapture()
            throw error
        }
    }

    func stopCapture() async throws {
        // A native start may complete after the original request deadline.
        // Its own cleanup remains bounded and names only that subscription.
        try await Task { @MainActor in
            try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.5) {
                _ = try await CaptureServiceChannel.shared.call("paste.stop", ["id": id], on: connection)
            }
        }.value
    }
}
