// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Preparing a source can allocate a filter but cannot start a native stream.
@MainActor final class PasteCaptureService {
    private final class Subscription {
        let id: String
        let source: PasteVisibilityLease.Source
        let stillCovered: @MainActor () -> Bool
        let deadline: TimeInterval
        var expiry: Task<Void, Never>?
        var start: Task<Void, Error>?
        var stop: Task<Void, Error>?

        init(_ id: String, _ source: PasteVisibilityLease.Source, until deadline: TimeInterval,
             stillCovered: @escaping @MainActor () -> Bool) {
            self.stillCovered = stillCovered
            self.id = id
            self.source = source
            self.deadline = deadline
        }
    }

    private let sharing: WindowSharing
    private let sendEvent: ([String: Any]) -> Void
    private let queue = DispatchQueue(label: "computer-use.paste-frames")
    private var subscription: Subscription?
    private var closing = false

    init(sharing: WindowSharing, sendEvent: @escaping ([String: Any]) -> Void) {
        self.sharing = sharing
        self.sendEvent = sendEvent
    }

    func call(_ method: String, _ params: [String: Any]) async throws -> [String: Any] {
        guard let id = params["id"] as? String, UUID(uuidString: id) != nil else {
            throw DriverError("invalid paste visibility subscription", code: .invalidRequest)
        }
        switch method {
        case "paste.prepare":
            return ["prepared": try await prepare(id, params)]
        case "paste.start":
            guard !closing, let sub = subscription, sub.id == id else { return ["started": false] }
            try sharing.checkAvailable()
            if sub.start == nil {
                guard ProcessInfo.processInfo.systemUptime < sub.deadline, sub.stillCovered() else {
                    retire(sub)
                    return ["started": false]
                }
                sub.expiry?.cancel()
                sub.start = Task { try await ScreenCaptureReply.start(sub.source.stream) }
            }
            do { try await sub.start?.value }
            catch { retire(sub); throw error }
            return ["started": subscription === sub]
        case "paste.stop":
            if let sub = subscription, sub.id == id { try await stop(sub) }
            return [:]
        default:
            throw DriverError("unknown paste visibility request", code: .invalidRequest)
        }
    }

    private func prepare(_ id: String, _ params: [String: Any]) async throws -> Bool {
        guard let fields = params["window"] as? [String: Any], let cutoff = params["deadline"] as? TimeInterval,
              cutoff.isFinite else { throw DriverError("invalid paste visibility window", code: .invalidRequest) }
        let window = try MediaWindowMapping.decode(fields)
        guard !closing, #available(macOS 15.2, *), let owner = NativeProcessIdentity.read(window.pid),
              owner.incarnation == params["incarnation"] as? String, owner.executable == params["executable"] as? String
        else { return false }
        try sharing.checkAvailable()
        let source = try await PasteVisibilityCapture.source(window, owner: owner, deadline: cutoff, queue: queue,
            onReady: { [weak self] in
                Task { @MainActor in
                    guard let self, self.subscription?.id == id else { return }
                    self.sendEvent(["kind": "paste.frame", "id": id])
                }
            }, onStop: { [weak self] error in
                Task { @MainActor in
                    guard let self, let sub = self.subscription, sub.id == id else { return }
                    self.retire(sub)
                    let failure = error as NSError
                    self.sendEvent(["kind": "paste.ended", "id": id, "domain": failure.domain, "code": failure.code])
                    await self.sharing.previewInterrupted(failure)
                }
            })
        try RequestDiagnostics.checkCancellation()
        guard !closing, let source, ProcessInfo.processInfo.systemUptime < cutoff else { return false }
        try sharing.checkAvailable()
        if let previous = subscription {
            guard previous.start == nil else { return false }
            retire(previous)
        }
        let sub = Subscription(id, source, until: cutoff) {
            PasteVisibilityCapture.matchesCoveredWindow(window, owner: owner)
        }
        subscription = sub
        sub.expiry = Task { [weak self, weak sub] in
            do { try await Task.sleep(for: .seconds(max(0, cutoff - ProcessInfo.processInfo.systemUptime))) } catch { return }
            if let sub, sub.start == nil { self?.retire(sub) }
        }
        return true
    }

    private func retire(_ sub: Subscription) {
        guard subscription === sub else { return }
        sub.expiry?.cancel()
        sub.source.invalidate()
        subscription = nil
    }

    private func stop(_ sub: Subscription) async throws {
        if let stop = sub.stop { return try await stop.value }
        guard let start = sub.start else { retire(sub); return }
        let stop = Task { @MainActor in
            // A start submitted before a disconnect may still complete. Only stop this peer's stream.
            guard (try? await start.value) != nil, subscription === sub else { return }
            try await ScreenCaptureReply.stop(sub.source.stream)
            retire(sub)
        }
        sub.stop = stop
        do { try await stop.value }
        catch { sub.stop = nil; throw error }
    }

    func close() async -> Bool {
        closing = true
        guard let sub = subscription else { return true }
        do { try await stop(sub); return true } catch { return false }
    }
}

@MainActor final class RemotePasteVisibilityStream: WindowSharingStream {
    private let id = UUID().uuidString
    private let channel: CaptureServiceChannel
    private let connection: CaptureWire
    private var ready = false
    private var startUnconfirmed = false

    private init(_ channel: CaptureServiceChannel, _ connection: CaptureWire) {
        self.channel = channel
        self.connection = connection
    }

    static func source(
        _ window: WindowGeometry.WindowMapping, owner: NativeProcessIdentity, deadline: TimeInterval,
        channel: CaptureServiceChannel = .shared,
        stopped: @escaping @MainActor @Sendable (Error) async -> Void
    ) async throws -> PasteVisibilityLease.Source? {
        guard let connection = try await channel.connectionForPreparation(until: deadline) else { return nil }
        let stream = RemotePasteVisibilityStream(channel, connection)
        let params: [String: Any] = ["id": stream.id, "window": MediaWindowMapping.encode(window),
            "incarnation": owner.incarnation, "executable": owner.executable, "deadline": deadline]
        do {
            let result = try await RequestDiagnostics.$deadline.withValue(deadline) {
                try await channel.call("paste.prepare", params, on: connection)
            }
            guard result["prepared"] as? Bool == true, ProcessInfo.processInfo.systemUptime < deadline else { return nil }
        } catch is RequestDeadlineExceeded {
            try RequestDiagnostics.checkCancellation()
            return nil
        }
        channel.observe("paste.frame", owner: stream) { [weak stream] event in
            if let stream, event["id"] as? String == stream.id { stream.ready = true }
        }
        channel.observe("paste.ended", owner: stream) { [weak stream] event in
            guard let stream, event["id"] as? String == stream.id, let domain = event["domain"] as? String,
                  let code = event["code"] as? Int else { return }
            stream.ready = false
            stream.startUnconfirmed = false
            Task { await stopped(NSError(domain: domain, code: code)) }
        }
        channel.observe("disconnected", owner: stream) { [weak stream] _ in stream?.ready = false }
        return .init(stream: stream, isReady: { stream.ready }, invalidate: { stream.ready = false },
                     startUnconfirmed: { stream.startUnconfirmed })
    }

    func startCapture() async throws {
        let result = try await channel.call("paste.start", ["id": id], on: connection) { self.startUnconfirmed = true }
        startUnconfirmed = false
        guard result["started"] as? Bool == true else {
            throw DriverError("paste visibility source expired before capture", code: .observationIncomplete)
        }
    }

    func stopCapture() async throws {
        try await Task { @MainActor in
            try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.5) {
                _ = try await channel.call("paste.stop", ["id": id], on: connection)
                startUnconfirmed = false
            }
        }.value
    }
}
