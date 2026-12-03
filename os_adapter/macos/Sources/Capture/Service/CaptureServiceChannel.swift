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

    func closeSession() async throws -> Set<CGWindowID> {
        closing = true
        let deadline = ProcessInfo.processInfo.systemUptime + 2
        let wire: CaptureWire?
        if let current { wire = current }
        else if let opening { wire = try await Self.waitForOpening(opening, until: deadline) }
        else { wire = nil }
        if let wire {
            defer { wire.stop() }
            let receipt = try await RequestDiagnostics.$deadline.withValue(deadline) {
                try await call("session.close", [:], on: wire)
            }
            guard let windows = receipt["windows"] as? [CGWindowID] else {
                throw DriverError("capture cleanup receipt missing window IDs", code: .desktopUnavailable)
            }
            return Set(windows)
        }
        if unconfirmedDisconnect {
            throw DriverError("media connection ended before cleanup could be confirmed", code: .desktopUnavailable)
        }
        return []
    }

    func call(_ method: String, _ params: [String: Any], on connection: CaptureWire? = nil) async throws -> [String: Any] {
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
            guard current === connection else { throw CaptureConnectionLost() }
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
                wire.send(frame)
            }
        } onCancel: {
            Task { @MainActor in self.abort(id, CancellationError()) }
        }
    }
}
