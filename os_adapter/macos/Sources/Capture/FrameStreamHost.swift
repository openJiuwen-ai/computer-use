// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit

/// One authenticated peer owns a set of leases. A disconnect drops exactly
/// those leases, including any acquisition still waiting for ScreenCaptureKit.
@MainActor final class FrameStreamHost {
    static let shared = FrameStreamHost()
    private var leases: [String: FrameStreamLease] = [:]
    private var acquiring = [String: UUID]()
    private var closed = false
    private weak var sharing: WindowSharing?
    let readers = FrameReaderValidity()

    init(sharing: WindowSharing? = nil) {
        self.sharing = sharing
        if sharing == nil {
            CaptureServiceChannel.shared.observe("disconnected", owner: self) { [weak self] _ in
                self?.readers.disconnected()
            }
        }
    }

    func request(_ raw: Any?, access: NativeResourceAccess) async throws -> [String: Any] {
        guard var params = raw as? [String: Any], let action = params["action"] as? String else {
            throw DriverError("frame stream request is incomplete", code: .invalidRequest)
        }
        sharing = access.sharing
        if action != "stop" {
            try access.sharing.checkAvailable()
            guard !access.sharing.pickerOnly else {
                throw DriverError("use the selected window's picker-authorized observation", code: .unsupportedOperation)
            }
            if action == "start" {
                try FrameStreamTarget.bind(&params, directory: access.directory)
                // The shared capture service can outlive this driver. Bind the
                // trusted host identity to this subscription, just as for a still.
                params["passiveWindow"] = NativeDesktopDecoration.hostWindow.map { "\($0.owner):\($0.number)" }
            }
            guard CGPreflightScreenCaptureAccess() else {
                throw DriverError("screen capture access is unavailable", code: .desktopUnavailable,
                                  captureAccessUnavailable: true)
            }
        }
        if action == "display" { return try FrameStreamTarget.display(params) }
        if action == "start" { return try await startReader(params) }
        guard let token = params["subscription"] as? String else {
            guard action == "stop" else { throw FrameStreamTarget.stale }
            await dropAll(on: readers.releaseAll())
            return ["stopped": true]
        }
        guard let page = readers[token] else {
            if action == "stop" { return ["stopped": false] }
            throw FrameStreamTarget.stale
        }
        if action == "stop" { readers.release(token) }
        guard let wire = page.connection else { return try await run(params) }
        // A vanished service is not a reason to reopen this token on another peer.
        let reply = try await CaptureServiceChannel.shared.call("frame.stream", params, on: wire)
        if action != "stop", readers[token] !== page { throw FrameStreamTarget.stale }
        return reply
    }

    private func startReader(_ params: [String: Any]) async throws -> [String: Any] {
        guard !closed, let token = params["name"] as? String else { throw FrameStreamTarget.stale }
        let page = try readers.reserve(token)
        let channel = CaptureServiceChannel.shared
        do {
            if CaptureServiceChannel.framesAvailable {
                // Only failure before the initial connection permits local capture.
                do {
                    page.connection = try await channel.connectionForPreparation(
                        until: RequestDiagnostics.deadline ?? ProcessInfo.processInfo.systemUptime + 5)
                    guard page.connection != nil else { throw RequestDeadlineExceeded() }
                } catch {
                    try RequestDiagnostics.rethrowCancellation(error)
                    diagnose(["kind": "frame_service_unavailable"])
                }
            }
            try sharing?.checkAvailable()
            guard !closed, readers[token] === page else { throw FrameStreamTarget.stale }
            var reply: [String: Any]
            if let wire = page.connection {
                reply = try await channel.call("frame.stream", params, on: wire)
                try channel.requireCurrent(wire)
            } else {
                reply = try await run(params)
            }
            try RequestDiagnostics.checkCancellation()
            try sharing?.checkAvailable()
            guard !closed, readers[token] === page else { throw FrameStreamTarget.stale }
            reply["validity"] = page.name
            return reply
        } catch {
            // An accepted start can lose its reply. Release this exact token on
            // the original wire and never reconnect just to clean up a lease.
            if readers[token] === page {
                readers.release(token)
                if let wire = page.connection {
                    _ = RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 1) {
                        Task { @MainActor in
                            _ = try? await channel.call("frame.stream", ["action": "stop", "subscription": token], on: wire)
                        }
                    }
                } else if let lease = leases.removeValue(forKey: token) {
                    await lease.close()
                }
            }
            throw error
        }
    }

    func run(_ params: [String: Any]) async throws -> [String: Any] {
        let action = try string(params["action"], label: "action")
        if action == "stop" {
            if let key = params["subscription"] as? String {
                if acquiring.removeValue(forKey: key) != nil { return ["stopped": true] }
                guard let lease = leases.removeValue(forKey: key) else { return ["stopped": false] }
                await lease.close()
            } else {
                await releaseAll()
            }
            return ["stopped": true]
        }
        guard !closed else { throw CancellationError() }
        try sharing?.checkAvailable()
        guard CGPreflightScreenCaptureAccess() else {
            throw DriverError("screen capture access is unavailable", code: .desktopUnavailable,
                              captureAccessUnavailable: true)
        }
        if action == "confirm" {
            guard let id = params["subscription"] as? String, let lease = leases[id],
                  let raw = params["checkpoint"] as? String, let checkpoint = UInt64(raw), checkpoint > 0
            else { return ["confirmed": false] }
            do {
                let confirmed = try await lease.producer.confirm(after: checkpoint)
                try sharing?.checkAvailable()
                return ["confirmed": confirmed && leases[id] === lease]
            } catch {
                await sharing?.previewInterrupted(error as NSError)
                throw error
            }
        }
        if action == "render" {
            guard let id = params["subscription"] as? String, let lease = leases[id] else { return [:] }
            return try lease.producer.render(params)
        }
        guard action == "start", let name = params["name"] as? String, !name.isEmpty,
              leases[name] == nil, acquiring[name] == nil, let fps = params["fps"] as? Int, (1...60).contains(fps)
        else { throw DriverError("invalid frame stream subscription", code: .invalidRequest) }
        let ticket = UUID()
        acquiring[name] = ticket
        defer { if acquiring[name] == ticket { acquiring.removeValue(forKey: name) } }
        let target = try await FrameStreamTarget.resolve(params)
        guard acquiring[name] == ticket else { throw CancellationError() }
        let lease = try await FrameStreamPool.acquire(target, name: name, fps: fps, sharing: sharing)
        do {
            try RequestDiagnostics.checkCancellation()
            try sharing?.checkAvailable()
            guard !closed, acquiring[name] == ticket, lease.producer.available else { throw FrameStreamTarget.stale }
        } catch {
            await lease.close()
            throw error
        }
        leases[name] = lease
        let producer = lease.producer
        var result: [String: Any] = [
            "name": producer.name, "subscription": name, "kind": target.key.kind,
            "width": producer.width, "height": producer.height, "fps": fps, "servicePID": getpid()
        ]
        if let process = target.key.process {
            result["pid"] = process.pid
            result["incarnation"] = process.incarnation
            result["windowId"] = target.key.id
        }
        return result
    }

    private func releaseAll() async {
        acquiring.removeAll()
        let active = leases
        leases.removeAll()
        for lease in active.values { await lease.close() }
    }

    /// Invalidate this peer synchronously, before any asynchronous cleanup.
    /// Other authorized readers keep their mappings and the shared producer.
    func revoke() {
        closed = true
        let wire = readers.releaseAll()
        Task { @MainActor in await dropAll(on: wire) }
    }

    func stop() async {
        closed = true
        await dropAll(on: readers.releaseAll())
    }

    private func dropAll(on wire: CaptureWire?) async {
        await releaseAll()
        if let wire {
            _ = try? await CaptureServiceChannel.shared.call("frame.stream", ["action": "stop"], on: wire)
        }
    }
}

@MainActor final class FrameStreamLease {
    let producer: FrameStreamProducer
    let id = UUID()
    private var active = true

    init(_ producer: FrameStreamProducer) { self.producer = producer }

    func close() async {
        guard active else { return }
        active = false
        producer.detach(id)
        await FrameStreamPool.release(self)
    }
}

/// Pool lifetime is independent of the first client. A second peer joining
/// during startup waits for the same in-flight start, not a second SCStream.
@MainActor enum FrameStreamPool {
    @MainActor private final class Entry {
        let producer: FrameStreamProducer
        let startup: Task<Void, Error>
        var users = [UUID: Int]()
        var owners = [UUID: WindowSharing]()
        var running = false

        init(target: FrameStreamTarget, name: String, fps: Int) throws {
            let producer = try FrameStreamProducer(target: target, name: name, fps: fps)
            self.producer = producer
            startup = Task { @MainActor in try await producer.start() }
            producer.interrupted = { [weak self] failure in
                guard let self else { return }
                for sharing in self.owners.values {
                    Task { @MainActor in await sharing.previewInterrupted(failure) }
                }
            }
        }
    }

    private static var entries = [FrameStreamTarget.Key: Entry]()
    private static var generations = [ObjectIdentifier: Entry]()

    static func acquire(_ target: FrameStreamTarget, name: String, fps: Int, sharing: WindowSharing?) async throws
        -> FrameStreamLease {
        let entry: Entry
        if let present = entries[target.key], present.producer.available {
            entry = present
        } else {
            entry = try Entry(target: target, name: name, fps: fps)
            entries[target.key] = entry
            generations[ObjectIdentifier(entry.producer)] = entry
        }
        let lease = FrameStreamLease(entry.producer)
        entry.users[lease.id] = fps
        entry.owners[lease.id] = sharing
        do {
            try await entry.startup.value
            entry.running = true
            try RequestDiagnostics.checkCancellation()
            try await entry.producer.setRate(entry.users.values.max() ?? fps)
            try sharing?.checkAvailable()
            guard entry.producer.available else { throw FrameStreamTarget.stale }
            return lease
        } catch {
            await lease.close()
            throw error
        }
    }

    static func release(_ lease: FrameStreamLease) async {
        let producer = lease.producer
        let id = ObjectIdentifier(producer)
        guard let entry = generations[id] else { return }
        entry.users.removeValue(forKey: lease.id)
        entry.owners.removeValue(forKey: lease.id)
        if let fps = entry.users.values.max() {
            if entry.running { try? await producer.setRate(fps) }
            return
        }
        generations.removeValue(forKey: id)
        if entries[producer.key] === entry { entries.removeValue(forKey: producer.key) }
        // Stop is independent of the cancellation or expiry of a reader.
        let cleanup = RequestDiagnostics.$deadline.withValue(nil) {
            Task { @MainActor in await producer.stop() }
        }
        await cleanup.value
    }

    static func pixels(_ mapping: WindowGeometry.WindowMapping, after checkpoint: UInt64) async throws -> WindowPixels? {
        guard let owner = NativeProcessIdentity.read(mapping.pid),
              let entry = entries.first(where: { key, value in
                  key.process == owner && key.id == mapping.id && key.crop == nil && value.running && value.producer.available
              })?.value else { return nil }
        return try await entry.producer.windowPixels(mapping, after: checkpoint)
    }
}
