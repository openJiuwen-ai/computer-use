// System pointer visibility belongs exclusively to the disposable renderer.
import AppKit

/// Only a fresh global input can hide the pointer. Repainting an idle marker
/// or finishing a previous request must never take it back from the user.
struct AgentPointerVisibility {
    enum Mode { case idle, user, agent }
    private var lastInput: TimeInterval?
    private var userUntil: TimeInterval = 0

    mutating func input(at now: TimeInterval) {
        lastInput = now
    }

    mutating func motion(source: Int64, driver: Int64, at now: TimeInterval) -> Bool {
        guard source != driver || driver <= 1 else { return false }
        userUntil = now + 1
        return true
    }

    func mode(at now: TimeInterval, holding: Bool) -> Mode {
        guard let lastInput else { return .idle }
        // Compare the input time to the user's grace period, not the repaint time.
        // Keep listening briefly after a handoff to cover continuous user movement.
        if lastInput < userUntil { return now < max(userUntil, lastInput + 1) ? .user : .idle }
        return now - lastInput < (holding ? 65 : 0.75) ? .agent : .idle
    }

    mutating func cancel() { lastInput = nil }
}

@MainActor final class AgentPointerHandoff {
    static let shared = AgentPointerHandoff()
    private let driver = Int64(getppid())
    private var visibility = AgentPointerVisibility()
    private var tap: CFMachPort?
    private var ownsHide = false
    private init() {}

    // Quartz accepts a background hide without changing the visible pointer.
    // Opt in only on this helper's own connection. Never activate the app.
    private lazy var supported: Bool = {
        typealias Connection = @convention(c) () -> UInt32
        typealias SetProperty = @convention(c) (UInt32, UInt32, CFString, CFBoolean) -> Int32
        guard let library = dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight", RTLD_LAZY | RTLD_LOCAL),
              let main = dlsym(library, "CGSMainConnectionID"),
              let property = dlsym(library, "CGSSetConnectionProperty") else { return false }
        let id = unsafeBitCast(main, to: Connection.self)()
        let set = unsafeBitCast(property, to: SetProperty.self)
        return id != 0 && set(id, id, "SetsCursorInBackground" as CFString, kCFBooleanTrue) == 0
    }()

    func input() {
        guard supported else { return }
        if tap == nil { startListening() }
        guard let tap, CGEvent.tapIsEnabled(tap: tap) else { stop(); return }
        visibility.input(at: ProcessInfo.processInfo.systemUptime)
    }

    // Listen only for motion, including movement with a button held. No
    // coordinates, clicks or key data are collected. The driver is the parent.
    private func startListening() {
        let types: [CGEventType] = [.mouseMoved, .leftMouseDragged, .rightMouseDragged, .otherMouseDragged]
        let mask = types.reduce(CGEventMask(0)) { $0 | (CGEventMask(1) << $1.rawValue) }
        guard let port = CGEvent.tapCreate(
            tap: .cgSessionEventTap, place: .tailAppendEventTap, options: .listenOnly,
            eventsOfInterest: mask, callback: { _, type, event, _ in
                MainActor.assumeIsolated {
                    if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
                        AgentPointerHandoff.shared.stop()
                    } else {
                        AgentPointerHandoff.shared.motion(source: event.getIntegerValueField(.eventSourceUnixProcessID))
                    }
                }
                return Unmanaged.passUnretained(event)
            }, userInfo: nil) else { return }
        guard let source = CFMachPortCreateRunLoopSource(nil, port, 0) else {
            CFMachPortInvalidate(port)
            return
        }
        tap = port
        CFRunLoopAddSource(CFRunLoopGetMain(), source, .commonModes)
    }

    func motion(source: Int64) {
        if visibility.motion(source: source, driver: driver, at: ProcessInfo.processInfo.systemUptime) {
            restore()
        }
    }

    func update(at now: TimeInterval, holding: Bool, painted: Bool = false) {
        guard let tap else { restore(); return }
        guard CGEvent.tapIsEnabled(tap: tap) else { stop(); return }
        switch visibility.mode(at: now, holding: holding) {
        case .idle: stop()
        case .user: restore()
        case .agent:
            if painted && !ownsHide { ownsHide = CGDisplayHideCursor(CGMainDisplayID()) == .success }
        }
    }

    func restore() {
        guard ownsHide else { return }
        if CGDisplayShowCursor(CGMainDisplayID()) == .success { ownsHide = false }
    }

    func stop() {
        visibility.cancel()
        restore()
        if let tap { CFMachPortInvalidate(tap) }
        tap = nil
    }
}
