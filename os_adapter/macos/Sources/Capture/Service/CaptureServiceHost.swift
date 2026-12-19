// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Darwin

@MainActor private final class MediaPeer {
    let wire: CaptureWire
    private var session: CaptureServiceSession?
    private var requests: [Int: Task<Void, Never>] = [:]
    private var lastRequest = 0

    init(_ fd: Int32) { wire = CaptureWire(fd) }

    func reply(_ fields: [String: Any]) {
        do { wire.send(try JSONSerialization.data(withJSONObject: fields)) }
        catch { wire.stop() }
    }

    func receive(_ data: Data) {
        guard let frame = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
            wire.stop(); return
        }
        guard let session else {
            guard frame["version"] as? Int == 1 else {
                wire.stop(); return
            }
            self.session = CaptureServiceSession { [weak self] event in self?.reply(["event": event]) }
            return
        }
        if let id = frame["cancel"] as? Int { requests[id]?.cancel(); return }
        guard let id = frame["id"] as? Int, id > lastRequest,
              let method = frame["method"] as? String, let params = frame["params"] as? [String: Any],
              let deadline = frame["deadline"] as? Double, deadline.isFinite else { wire.stop(); return }
        lastRequest = id
        // A lost framework callback can retain its task. Limit the damage to
        // that peer even if it keeps issuing requests after cancellation.
        guard method == "session.close" || requests.count < 32 else {
            reply(["id": id, "error": CaptureServiceFailure.encode(
                DriverError("capture session still has unfinished requests", code: .observationIncomplete))])
            return
        }
        let collection = (frame["collectionDeadline"] as? Double).map(ObservationBudget.init(collectionDeadline:))
        guard collection?.collectionDeadline.isFinite != false else { wire.stop(); return }
        let diagnosticID = frame["requestId"] as? Int64
        let metrics = frame["metrics"] as? Bool == true ? NativeMetrics(retainSpans: frame["metricSpans"] as? Bool == true) : nil
        let active = method == "session.close" ? Array(requests.values) : []
        for task in active { task.cancel() }
        requests[id] = Task { @MainActor [weak self, wire] in
            await RequestDiagnostics.$mediaDiagnostic.withValue({ packet in
                if let data = try? JSONSerialization.data(withJSONObject: ["diagnostic": packet]) { wire.send(data) }
            }) {
                await RequestDiagnostics.$id.withValue(diagnosticID) {
                    let response: [String: Any]
                    do {
                        for task in active { await task.value }
                        let value = try await RequestDiagnostics.$deadline.withValue(deadline) {
                            try await RequestDiagnostics.$observationBudget.withValue(collection) {
                                try await RequestDiagnostics.$metrics.withValue(metrics) {
                                    try RequestDiagnostics.checkCancellation()
                                    return try await session.call(method, params)
                                }
                            }
                        }
                        response = ["id": id, "value": value]
                    } catch { response = ["id": id, "error": CaptureServiceFailure.encode(error)] }
                    if var fields = metrics?.finish(method: method, status: response["error"] == nil ? "ok" : "error") {
                        fields["kind"] = "native_media_metrics"
                        diagnose(fields)
                    }
                    self?.reply(response)
                }
            }
            self?.requests.removeValue(forKey: id)
        }
    }

    func stop() async {
        for task in requests.values { task.cancel() }
        requests.removeAll()
        await session?.close()
        session = nil
    }
}

@MainActor final class CaptureServiceHost {
    private let endpoint: CaptureEndpoint
    private var clients: [ObjectIdentifier: MediaPeer] = [:]
    private var idle: Task<Void, Never>?

    init(_ endpoint: CaptureEndpoint) { self.endpoint = endpoint }

    private func armIdle(after delay: Duration) {
        idle?.cancel()
        idle = Task { @MainActor in
            do { try await Task.sleep(for: delay) } catch { return }
            if clients.isEmpty { exit(0) }
        }
    }

    private func accept(_ fd: Int32) {
        do { try endpoint.authenticate(fd) } catch { close(fd); return }
        idle?.cancel()
        let peer = MediaPeer(fd)
        let key = ObjectIdentifier(peer)
        clients[key] = peer
        peer.wire.start { [weak peer] data in peer?.receive(data) } disconnected: { [weak self] in
            guard let self, let peer = clients.removeValue(forKey: key) else { return }
            // Start the idle timer before cleanup: a lost stop callback cannot
            // keep a service alive after its last real client exits.
            if clients.isEmpty { armIdle(after: .seconds(2)) }
            Task { await peer.stop() }
        }
    }

    func serve() throws {
        guard let lock = try endpoint.lock("owner") else { return }
        defer { close(lock) }
        let listener = try endpoint.listen()
        defer { close(listener); _ = unlink(endpoint.socketPath) }
        armIdle(after: .seconds(8))
        DispatchQueue.global(qos: .userInitiated).async { [self] in
            while true {
                let fd = Darwin.accept(listener, nil, nil)
                if fd < 0 && errno == EINTR { continue }
                guard fd >= 0 else { return }
                DispatchQueue.main.sync { accept(fd) }
            }
        }
        NSApplication.shared.setActivationPolicy(.prohibited)
        NSApplication.shared.run()
    }
}
