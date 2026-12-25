// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Darwin
import Foundation

struct CaptureConnectionLost: ClassifiedFailure, CustomStringConvertible {
    let description = "capture service disconnected"
    let code = FailureCode.observationIncomplete
}

@MainActor final class CaptureServiceChannel {
    static let shared = CaptureServiceChannel()
    /// Only the standalone, parent-authorized execution driver delegates capture.
    static var isAvailable = false
    // Also used by bundled clients. Only media covered by a window or frame
    // authorization is shared; picker grants never leave the presenter.
    static var framesAvailable = false
    private var endpoint: CaptureEndpoint?

    /// A bundled driver's ordinary one-shot read should not start a service.
    /// It can join one which already owns a stream in the same authority.
    func hasWindowService() -> Bool {
        if Self.isAvailable { return true }
        guard Self.framesAvailable, !closing else { return false }
        if current != nil { return true }
        do {
            if endpoint == nil { endpoint = try CaptureEndpoint() }
            guard let endpoint, let fd = try endpoint.connect() else { return false }
            _ = try opened(fd)
            return true
        } catch {
            return false
        }
    }


    private struct Waiter {
        let result: CheckedContinuation<[String: Any], Error>
        let timer: Task<Void, Never>
    }

    private final class Observer {
        weak var owner: AnyObject?
        let handler: ([String: Any]) -> Void
        init(_ owner: AnyObject, _ handler: @escaping ([String: Any]) -> Void) {
            self.owner = owner
            self.handler = handler
        }
    }

    private var observers: [String: [Observer]] = [:]
    private var opening: Task<CaptureWire, Error>?
    private var current: CaptureWire?
    private var waiters: [Int: Waiter] = [:]
    private(set) var startedWindowIDs = Set<CGWindowID>()
    private var sequence = 0
    private var closing = false
    private var sharingRevoked = false
    private var unconfirmedDisconnect = false
    private var retryDelay: TimeInterval = 0
    private var nextConnect: TimeInterval = 0

    func observe(_ kind: String, owner: AnyObject, handler: @escaping ([String: Any]) -> Void) {
        observers[kind, default: []].removeAll { $0.owner == nil || $0.owner === owner }
        observers[kind, default: []].append(Observer(owner, handler))
    }

    private func notify(_ event: [String: Any]) {
        guard let kind = event["kind"] as? String else { return }
        observers[kind]?.removeAll { $0.owner == nil }
        for observer in observers[kind] ?? [] { observer.handler(event) }
    }

    private func receive(_ data: Data, from wire: CaptureWire) {
        guard current === wire else { return }
        guard let frame = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
            wire.stop(); return
        }
        // A reply confirms that this service accepted our connection and owns the live session.
        retryDelay = 0
        unconfirmedDisconnect = false
        if let packet = frame["diagnostic"] as? [String: Any] {
            RequestDiagnostics.$id.withValue(packet["requestId"] as? Int64) {
                if let values = packet["message"] as? [String: Any] { diagnose(values) }
                else if let text = packet["message"] as? String { diagnose(text) }
            }
            return
        }
        if let event = frame["event"] as? [String: Any] {
            if event["kind"] as? String == "sharing.userStopped" { sharingRevoked = true }
            if event["kind"] as? String == "sharing.window", let id = event["id"] as? CGWindowID,
               let started = event["started"] as? Bool {
                if started { startedWindowIDs.insert(id) } else { startedWindowIDs.remove(id) }
            }
            notify(event)
            return
        }
        guard let id = frame["id"] as? Int, let waiter = waiters.removeValue(forKey: id) else { return }
        waiter.timer.cancel()
        if let value = frame["value"] as? [String: Any] { waiter.result.resume(returning: value) }
        else { waiter.result.resume(throwing: CaptureServiceFailure.decode(frame["error"] as? [String: Any] ?? [:])) }
    }

    private func lost(_ wire: CaptureWire) {
        guard current === wire else { return }
        current = nil
        if !closing {
            unconfirmedDisconnect = true
            retryDelay = min(1, max(0.05, retryDelay * 2))
            nextConnect = ProcessInfo.processInfo.systemUptime + retryDelay
            diagnose(["kind": "capture_service_disconnected", "retryAfterMs": Int(retryDelay * 1000)])
        }
        let pending = waiters
        waiters.removeAll()
        for waiter in pending.values {
            waiter.timer.cancel()
            waiter.result.resume(throwing: sharingRevoked ? WindowSharing.userStopFailure : CaptureConnectionLost())
        }
        notify(["kind": "disconnected"])
    }

    @discardableResult func opened(_ fd: Int32) throws -> CaptureWire {
        guard !closing else { close(fd); throw CancellationError() }
        startedWindowIDs.removeAll()
        let wire = CaptureWire(fd)
        let hello: [String: Any] = ["version": 1]
        wire.send(try JSONSerialization.data(withJSONObject: hello))
        current = wire
        wire.start { [weak self, weak wire] data in
            if let wire { self?.receive(data, from: wire) }
        } disconnected: { [weak self, weak wire] in
            if let wire { self?.lost(wire) }
        }
        return wire
    }

    /// Each caller can leave the shared startup independently. Its budget and cancellation
    /// belong to that request; the connection attempt has its own five-second lifecycle.
    static func waitForOpening(_ startup: Task<CaptureWire, Error>, until deadline: TimeInterval) async throws -> CaptureWire {
        try await CaptureReply.wait(until: deadline) { reply in
            Task { @MainActor in
                do { reply(try await startup.value, nil) }
                catch { reply(nil, error) }
            }
        }
    }

    private func open(deadline: TimeInterval) async throws -> CaptureWire {
        if let current { return current }
        if opening == nil {
            opening = Task { @MainActor in
                defer { opening = nil }
                return try await connect(until: ProcessInfo.processInfo.systemUptime + 5)
            }
        }
        return try await Self.waitForOpening(opening!, until: deadline)
    }

    func connectionForPreparation(until deadline: TimeInterval) async throws -> CaptureWire? {
        try RequestDiagnostics.checkCancellation()
        let cutoff = min(deadline, RequestDiagnostics.deadline ?? .infinity)
        guard ProcessInfo.processInfo.systemUptime < cutoff else { return nil }
        do {
            let wire = try await open(deadline: cutoff)
            try RequestDiagnostics.checkCancellation()
            return ProcessInfo.processInfo.systemUptime < cutoff ? wire : nil
        } catch is RequestDeadlineExceeded {
            try RequestDiagnostics.checkCancellation()
            return nil
        }
    }

    private func connect(until deadline: TimeInterval) async throws -> CaptureWire {
        let delay = nextConnect - ProcessInfo.processInfo.systemUptime
        if delay > 0 { try await Task.sleep(for: .seconds(delay)) }
        let endpoint = try CaptureEndpoint()
        var election: Int32?
        var process: Process?
        defer { if let election { close(election) } }
        while ProcessInfo.processInfo.systemUptime < deadline {
            if let fd = try endpoint.connect() { return try opened(fd) }
            if election == nil { election = try endpoint.lock("startup") }
            if election != nil && process == nil {
                if let fd = try endpoint.connect() { return try opened(fd) }
                process = try endpoint.launch()
            }
            if let process, !process.isRunning {
                throw DriverError("capture service exited during startup (\(process.terminationStatus))", code: .desktopUnavailable)
            }
            try await Task.sleep(for: .milliseconds(15))
        }
        throw RequestDeadlineExceeded()
    }

    private func abort(_ id: Int, _ error: Error) {
        guard let waiter = waiters.removeValue(forKey: id) else { return }
        waiter.timer.cancel()
        if let data = try? JSONSerialization.data(withJSONObject: ["cancel": id]) { current?.send(data) }
        waiter.result.resume(throwing: error)
    }

    func closeSession() async {
        closing = true
        opening?.cancel()
        guard let wire = current else {
            if unconfirmedDisconnect { diagnose(["kind": "capture_cleanup_unconfirmed", "reason": "media disconnected"]) }
            return
        }
        defer { wire.stop() }
        // EOF releases every resource of this peer. Only window streams can leave a
        // sharing panel that the execution driver's final focus check needs to wait for.
        guard !startedWindowIDs.isEmpty else { return }
        do {
            try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.2) {
                _ = try await call("session.close", [:], on: wire)
            }
        } catch {
            diagnose(["kind": "capture_cleanup_unconfirmed", "error": String(describing: error)])
        }
    }

    func requireCurrent(_ connection: CaptureWire) throws {
        guard current === connection else { throw CaptureConnectionLost() }
    }

    func call(_ method: String, _ params: [String: Any], on connection: CaptureWire? = nil,
              onSend: (() -> Void)? = nil) async throws -> [String: Any] {
        guard !closing || method == "session.close" else { throw CancellationError() }
        try RequestDiagnostics.checkCancellation()
        let now = ProcessInfo.processInfo.systemUptime
        let deadline = RequestDiagnostics.deadline ?? now + 30
        let collecting = ["window.catalogue", "window.pixels", "desktop.pixels"].contains(method)
        let collection = collecting ? RequestDiagnostics.observationBudget?.collectionDeadline : nil
        let cutoff = min(deadline, collection ?? .infinity)
        func expiry() -> Error { cutoff < deadline ? ObservationBudgetExceeded() : RequestDeadlineExceeded() }
        let wire: CaptureWire
        if let connection {
            try requireCurrent(connection)
            wire = connection
        } else {
            do { wire = try await open(deadline: cutoff) }
            catch is RequestDeadlineExceeded {
                if ProcessInfo.processInfo.systemUptime >= cutoff { throw expiry() }
                throw RequestDeadlineExceeded()
            }
        }
        try Task.checkCancellation()
        let remaining = cutoff - ProcessInfo.processInfo.systemUptime
        guard remaining > 0 else { throw expiry() }
        sequence += 1
        let id = sequence
        var envelope: [String: Any] = ["id": id, "method": method, "params": params, "deadline": deadline]
        envelope["collectionDeadline"] = collection
        envelope["requestId"] = RequestDiagnostics.id
        envelope["metrics"] = RequestDiagnostics.metrics != nil && collecting
        if RequestDiagnostics.metrics?.retainsSpans == true { envelope["metricSpans"] = true }
        let frame = try JSONSerialization.data(withJSONObject: envelope)
        return try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { result in
                let timer = Task { @MainActor in
                    do { try await Task.sleep(for: .seconds(remaining)) } catch { return }
                    abort(id, expiry())
                }
                waiters[id] = Waiter(result: result, timer: timer)
                onSend?()
                wire.send(frame)
            }
        } onCancel: {
            Task { @MainActor in self.abort(id, CancellationError()) }
        }
    }
}
