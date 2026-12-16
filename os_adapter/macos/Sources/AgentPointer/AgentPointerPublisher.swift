// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import CoreGraphics
import Darwin

struct AgentPointerSurface: Codable, Sendable {
    let id: CGWindowID
    let pid: pid_t
    let frame: CGRect
}

extension AgentPointerSurface {
    init(_ window: WindowGeometry.WindowMapping) {
        self.init(id: window.id, pid: window.pid, frame: window.frame)
    }
}

/// The only wire type. No user content, keypresses, application handles or operation tokens.
struct AgentPointerFrame: Codable, Sendable {
    enum Kind: String, Codable { case begin, observe, aim, move, down, held, ended, finish, stop }
    let kind: Kind
    let generation: UInt64
    var window: AgentPointerSurface?
    var point: CGPoint?
    var role: String?
    var button: String?
    var global: Bool?
    var pulses: Int?
    var direction: String?
    var dragging: Bool?
    var success: Bool?
    var continuesHold: Bool?
}

struct AgentPointerRoles: Decodable, Sendable {
    let glyphs: [String: [Double]]
    let intents: [String: String]
    let keys: [String: String]
    let elements: [String: String]

    static var folder: URL? {
        (Bundle.main.resourceURL ?? Bundle.main.executableURL?.deletingLastPathComponent())?
            .appendingPathComponent("agent-pointer", isDirectory: true)
    }

    static func load(from folder: URL?) -> Self? {
        guard let url = folder?.appendingPathComponent("roles.json"), let data = try? Data(contentsOf: url) else {
            return nil
        }
        return try? JSONDecoder().decode(Self.self, from: data)
    }
}

enum AgentPointerNotice: Sendable {
    case begin(AgentPointerFrame, intent: String, shortcut: String?)
    case index(Snapshot)
    case aim(AgentPointerFrame, reference: String)
    case frame(AgentPointerFrame)

    // The publication is frozen. Its auxiliary raw records contain Any. The consumer
    // reads only the typed Swift point/size/string cases, never raw records or handles.
    struct Snapshot: @unchecked Sendable {
        let nodes: [NativeObservationEncoding.PublishedNode]
    }
}

struct AgentPointerPublisher {
    let roles: AgentPointerRoles?
    private var elements = [String: (CGPoint, String?, TimeInterval)]()
    private var aimed: AgentPointerFrame?
    private var pointerIntent: NativePointerIntent.Kind?
    private var intentRole: String?

    init(roles: AgentPointerRoles?) { self.roles = roles }

    mutating func frame(_ notice: AgentPointerNotice, now: TimeInterval) -> AgentPointerFrame? {
        switch notice {
        case .index(let snapshot):
            for node in snapshot.nodes.prefix(4096) {
                guard let fields = node.properties else { continue }
                var origin: CGPoint?, size: CGSize?, role: String?, subrole: String?
                var editable = false, disabled = false, busy = false
                for case .field(let field) in fields {
                    switch (field.name, field.value) {
                    case ("AXPosition", .point(let x, let y)): origin = .init(x: x, y: y)
                    case ("AXSize", .size(let w, let h)): size = .init(width: w, height: h)
                    case ("AXEditable", .boolean(true)): editable = true
                    case ("AXEnabled", .boolean(false)): disabled = true
                    case ("AXElementBusy", .boolean(true)): busy = true
                    case ("AXRole", .string(let name)): role = roles?.elements[name.lowercased()]
                    case ("AXSubrole", .string(let name)): subrole = roles?.elements[name.lowercased()]
                    default: break
                    }
                }
                guard let origin, let size else { continue }
                let rect = CGRect(origin: origin, size: size)
                guard AgentPointerGeometry.valid(rect) else { elements[node.id] = nil; continue }
                if elements.count >= 8192 { elements.removeAll(keepingCapacity: true) }
                let base = editable ? "text" : subrole ?? role
                let cue = disabled ? "not-allowed" : busy ? "progress" : base
                elements[node.id] = (CGPoint(x: rect.midX, y: rect.midY), cue, now)
            }
            return nil
        case .begin(var frame, let intent, let shortcut):
            aimed = nil
            pointerIntent = NativePointerIntent.Kind(rawValue: intent)
            intentRole = roles?.intents[intent] ?? shortcut.flatMap { roles?.keys[$0.lowercased()] }
            frame.role = intentRole
            frame.continuesHold = intent == "drag_move" || intent == "drag_end"
            return frame
        case .aim(var frame, let reference):
            if let (point, role, sample) = elements[reference], now - sample <= 30,
                frame.window?.frame.contains(point) != false
            {
                frame.point = point
                frame.role = intentRole ?? role
                aimed = frame
            } else {
                frame.role = intentRole
                frame.pulses = nil
            }
            return frame
        case .frame(var frame):
            if frame.kind == .move, let aimed, aimed.generation == frame.generation {
                // An editor activation is preparation. A real pointer dispatch supersedes
                // the sampled centre, but its feedback may already have been emitted.
                guard pointerIntent != nil, frame.point != nil else { return nil }
                if (aimed.pulses ?? 0) > 0 { frame.pulses = 0 }
                if aimed.direction != nil { frame.direction = nil }
            }
            if frame.kind == .stop { elements.removeAll() }
            return frame
        }
    }

    static func forward(_ events: AsyncStream<AgentPointerNotice>, executable: URL) async {
        var publisher = AgentPointerPublisher(roles: .load(from: AgentPointerRoles.folder))
        let encoder = JSONEncoder()
        let process = Process(), input = Pipe()
        process.executableURL = executable
        process.arguments = ["--agent-pointer"]
        process.standardInput = input
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        let writer = input.fileHandleForWriting
        let fd = writer.fileDescriptor
        guard fcntl(fd, F_SETFL, O_NONBLOCK) == 0 else { return }
        var started = false
        defer {
            try? writer.close()
            if started {
                DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + 0.5) {
                    if process.isRunning { kill(process.processIdentifier, SIGKILL) }
                }
            }
        }
        for await event in events {
            guard let frame = publisher.frame(event, now: ProcessInfo.processInfo.systemUptime),
                var data = try? encoder.encode(frame), data.count < PIPE_BUF else { continue }
            if !started {
                guard frame.kind != .stop && frame.kind != .finish else { continue }
                do { try process.run() } catch { return }
                started = true
                if let identity = NativeProcessIdentity.read(process.processIdentifier) {
                    await AgentPointer.register(identity)
                    process.terminationHandler = { _ in
                        Task { @MainActor in AgentPointer.unregister(identity) }
                    }
                }
            }
            data.append(10)
            // One nonblocking, atomic write. The driver already ignores SIGPIPE.
            let sent = data.withUnsafeBytes { Darwin.write(fd, $0.baseAddress, $0.count) }
            if sent < 0 && errno != EAGAIN && errno != EINTR { return }
        }
    }
}
