// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import CoreGraphics
import Darwin

typealias AgentPointerSurface = NativePointerActivity.Window

/// The only wire type. No user content, keypresses, application handles or operation tokens.
struct AgentPointerFrame: Codable, Sendable {
    enum Kind: String, Codable { case task, begin, observe, aim, move, down, held, ended, finish, stop }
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

struct AgentPointerPublisher {
    let roles: AgentPointerRoles?
    private var index = AgentPointerIndex()
    private var intent: String?
    private var intentRole: String?
    private var targeted = false, pulsed = false
    private var direction: String?
    private var count = 1

    init(roles: AgentPointerRoles?) { self.roles = roles }

    mutating func frame(_ event: NativePointerActivity.Event, now: TimeInterval) -> AgentPointerFrame? {
        switch event {
        case .task:
            return .init(kind: .task, generation: 0)
        case .observation(let line):
            autoreleasepool { index.update(line, roles: roles, now: now) }
            return nil
        case .begin(let id, let kind, let key, let global, let button, let clicks, let scroll):
            targeted = false
            pulsed = false
            count = clicks
            direction = kind == "scroll" ? scroll : nil
            intent = kind
            intentRole = roles?.intents[kind] ?? key.flatMap { roles?.keys[$0.lowercased()] }
            return .init(kind: .begin, generation: id, role: intentRole, button: button, global: global,
                         continuesHold: kind == "drag_move" || kind == "drag_end")
        case .window(let id, let window):
            return .init(kind: .observe, generation: id, window: window)
        case .target(let id, let reference, let window):
            guard !targeted, intent?.hasPrefix("drag_") != true else { return nil }
            guard let (point, role) = index.lookup(reference, in: window, now: now) else {
                return .init(kind: .aim, generation: id, window: window, role: intentRole)
            }
            targeted = true
            pulsed = intent == "click"
            defer { direction = nil }
            return .init(kind: .aim, generation: id, window: window, point: point, role: intentRole ?? role,
                         pulses: pulsed ? count : 0, direction: direction)
        case .posted(let id, let type, let point, let window, let kind, let clicks):
            // A dispatch can refine an observed centre without replaying a pulse.
            if targeted && NativePointerIntent.Kind(rawValue: intent ?? "") == nil { return nil }
            let click = !pulsed && kind == "click" && [.leftMouseDown, .rightMouseDown, .otherMouseDown].contains(type)
            pulsed = pulsed || click
            defer { direction = nil }
            return .init(kind: .move, generation: id, window: window, point: point,
                         pulses: click ? clicks : 0, direction: direction, dragging: kind == "drag" ? type != .leftMouseUp : nil)
        case .held(let id, let type, let point, let window):
            guard type == .leftMouseDown || type == .leftMouseDragged || type == .mouseMoved else { return nil }
            return .init(kind: type == .leftMouseDown ? .down : .held, generation: id,
                         window: window, point: point)
        case .released(let id, let point, let window, let dispatch):
            return .init(kind: .ended, generation: id, window: window, point: point, success: dispatch == "dispatched")
        case .finish(let id, let success):
            return .init(kind: .finish, generation: id, success: success)
        case .stop(let id):
            index = AgentPointerIndex()
            return .init(kind: .stop, generation: id)
        }
    }

    static func forward(_ events: AsyncStream<NativePointerActivity.Event>, executable: URL) async {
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
                // Ordinary read-only SDK connections never start a renderer.
                guard frame.kind == .task || frame.kind == .begin else { continue }
                do { try process.run() } catch { return }
                started = true
                if let identity = NativeProcessIdentity.read(process.processIdentifier) {
                    await NativeDesktopDecoration.register(identity)
                    process.terminationHandler = { _ in
                        Task { @MainActor in NativeDesktopDecoration.unregister(identity) }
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
