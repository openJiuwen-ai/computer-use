// System pointer visibility belongs exclusively to the disposable renderer.
import AppKit
import notify

/// AX and screen-point input can come from different drivers. The last
/// input gets the next turn. An exclusive nonblocking lock on an existing
/// read-only asset also covers the interval before the old panel retires.
final class AgentPointerLease {
    private let path: String?
    private let owner: UInt64
    private var token: Int32 = -1
    private var lock: Int32 = -1

    init(path: String?, owner: UInt64 = UInt64(getpid())) {
        self.path = path
        self.owner = owner
        let name = "user.uid.\(getuid()).computer-use.pointer.\(path ?? "")"
        if notify_register_check(name, &token) != 0 { token = -1 }
    }

    func request() {
        if token >= 0 { notify_set_state(token, owner) }
    }

    var current: Bool {
        var latest: UInt64 = 0
        return token < 0 || notify_get_state(token, &latest) != 0 || latest == owner
    }

    func acquire() -> Bool {
        guard current, let path else { return false }
        if lock < 0 { lock = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_EXLOCK) }
        return lock >= 0
    }

    func release() {
        if lock >= 0 { close(lock); lock = -1 }
    }

    deinit {
        release()
        if token >= 0 { notify_cancel(token) }
    }
}

/// Only a desktop task owns the interval between operations. An ordinary
/// SDK action must wait for fresh input after yielding to the user.
struct AgentPointerVisibility {
    enum Mode { case idle, user, agent }
    private let task: Bool
    private var lastInput: TimeInterval?
    private var userUntil: TimeInterval = 0

    init(task: Bool = false) { self.task = task }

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
        if task { return now < userUntil ? .user : .agent }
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
    private var visibility = AgentPointerVisibility(task: AgentPointer.taskScoped)
    private var tap: CFMachPort?
    private var ownsHide = false
    private let lease = AgentPointerLease(path: AgentPointerRoles.folder?.appendingPathComponent("roles.json").path)
    var retirePanel: (() -> Void)?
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
        let now = ProcessInfo.processInfo.systemUptime
        visibility.input(at: now)
        if AgentPointer.taskScoped || visibility.mode(at: now, holding: false) == .agent { lease.request() }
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

    /// A prepared panel can be ordered in only after the system cursor
    /// was successfully hidden. Idle paints can never renew this interval.
    func update(at now: TimeInterval, holding: Bool, ready: Bool = false) -> Bool {
        guard let tap, CGEvent.tapIsEnabled(tap: tap), lease.current else { stop(); return false }
        switch visibility.mode(at: now, holding: holding) {
        case .idle: stop()
        case .user: restore()
        case .agent:
            if !ready { return true }
            guard lease.acquire() else { return false }
            if !ownsHide { ownsHide = CGDisplayHideCursor(CGMainDisplayID()) == .success }
            if !ownsHide { stop() }
            return ownsHide
        }
        return false
    }

    func restore() {
        if ownsHide {
            retirePanel?()
            guard CGDisplayShowCursor(CGMainDisplayID()) == .success else { return }
            ownsHide = false
        }
        lease.release()
    }

    func stop() {
        visibility.cancel()
        restore()
        if let tap { CFMachPortInvalidate(tap) }
        tap = nil
    }
}
