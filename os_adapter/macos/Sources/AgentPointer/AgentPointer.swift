// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Write-only adapter. Yielding a value never runs the renderer, opens a pipe,
/// looks up a provider, or waits for a frame. The driver cannot consume UI state.
@MainActor final class AgentPointer {
    @TaskLocal static var current: Activity?
    static let windowTitle = "Computer Use Agent Pointer · v1"

    // A helper registers with LaunchServices before it has any visible windows.
    // Track its actual process lifetime, not an application name or a reusable PID.
    private static var renderers = [pid_t: NativeProcessIdentity]()

    static func register(_ identity: NativeProcessIdentity) {
        renderers[identity.pid] = identity
    }

    static func unregister(_ identity: NativeProcessIdentity) {
        if renderers[identity.pid] == identity { renderers[identity.pid] = nil }
    }

    static func isRenderer(_ app: NSRunningApplication) -> Bool {
        guard let owner = renderers[app.processIdentifier] else { return false }
        return NativeProcessIdentity.read(owner.pid) == owner
    }

    static func isDecoration(id: CGWindowID, pid: pid_t, title: String?) -> Bool {
        title == windowTitle && NSRunningApplication(processIdentifier: pid)?.executableURL == Bundle.main.executableURL
    }
    static func isDecoration(_ info: [String: Any]) -> Bool {
        guard let id = (info[kCGWindowNumber as String] as? NSNumber)?.uint32Value,
            let pid = (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value
        else { return false }
        return isDecoration(id: id, pid: pid, title: info[kCGWindowName as String] as? String)
    }

    private let output: AsyncStream<AgentPointerNotice>.Continuation?
    private var generation: UInt64 = 0

    init() {
        guard ProcessInfo.processInfo.environment["COMPUTER_USE_POINTER"] != "0",
            let executable = Bundle.main.executableURL, executable.lastPathComponent == "computer-use-driver"
        else { output = nil; return }
        let (events, continuation) = AsyncStream<AgentPointerNotice>.makeStream(bufferingPolicy: .bufferingNewest(32))
        output = continuation
        Task.detached(priority: .utility) { await AgentPointerPublisher.forward(events, executable: executable) }
    }

    deinit { output?.finish() }

    func begin(kind: String, key: String?, global: Bool, button: String, direction: String?) -> Activity? {
        guard let output else { return nil }
        generation &+= 1
        let frame = AgentPointerFrame(kind: .begin, generation: generation, button: button, global: global)
        output.yield(.begin(frame, intent: kind, shortcut: key))
        return Activity(output, generation: generation, direction: direction)
    }

    func observe(_ window: WindowGeometry.WindowMapping) {
        output?.yield(.frame(.init(kind: .observe, generation: generation, window: .init(window))))
    }

    func index(_ publication: NativeObservationEncoding.Publication) {
        output?.yield(.index(.init(nodes: publication.nodes)))
    }

    func stop() { output?.yield(.frame(.init(kind: .stop, generation: generation))) }
    func shutdown() { output?.finish() }

    @MainActor final class Activity {
        private let output: AsyncStream<AgentPointerNotice>.Continuation
        private let generation: UInt64
        private var aimed = false
        private var pulsed = false
        private var succeeded = true
        private var direction: String?

        init(_ output: AsyncStream<AgentPointerNotice>.Continuation, generation: UInt64, direction: String?) {
            self.output = output
            self.generation = generation
            self.direction = direction
        }

        func aim(reference: String, window: WindowGeometry.WindowMapping?, pulse: Bool, count: Int) {
            guard !aimed else { return }
            aimed = true
            let frame = AgentPointerFrame(
                kind: .aim, generation: generation, window: window.map(AgentPointerSurface.init),
                pulses: pulse ? count : 0, direction: direction)
            output.yield(.aim(frame, reference: reference))
        }

        func move(
            to point: CGPoint, window: WindowGeometry.WindowMapping?, pulse: Bool = false, count: Int = 1,
            dragging: Bool? = nil
        ) {
            guard NativeInputActivity.stage != .preparation else { return }
            let frame = AgentPointerFrame(
                kind: .move, generation: generation, window: window.map(AgentPointerSurface.init), point: point,
                pulses: pulse && !pulsed ? count : 0, direction: direction, dragging: dragging)
            output.yield(.frame(frame))
            direction = nil
            pulsed = pulsed || pulse
        }

        func recordOutcome(success: Bool) { succeeded = success }

        func heldEvent(_ type: CGEventType, at point: CGPoint, window: WindowGeometry.WindowMapping?) {
            guard type == .leftMouseDown || type == .leftMouseDragged || type == .mouseMoved else { return }
            output.yield(.frame(.init(
                kind: type == .leftMouseDown ? .down : .held, generation: generation,
                window: window.map(AgentPointerSurface.init), point: point)))
        }

        func ended(at point: CGPoint, window: WindowGeometry.WindowMapping?) {
            output.yield(.frame(.init(
                kind: .ended, generation: generation, window: window.map(AgentPointerSurface.init), point: point)))
        }

        func finish(success: Bool) {
            output.yield(.frame(.init(kind: .finish, generation: generation, success: success && succeeded)))
        }
    }
}
