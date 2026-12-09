// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Window-scoped input. Optional SPI capabilities belong to their own routes;
/// a missing background transport does not disable ordinary foreground input.
@MainActor enum BackgroundEvents {
    private typealias SetLocation = @convention(c) (CGEvent, CGPoint) -> Void
    private typealias SetField = @convention(c) (CGEvent, UInt32, Int64) -> Void
    private typealias MainConnection = @convention(c) () -> UInt32
    private static let library = dlopen(
        "/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight", RTLD_LAZY | RTLD_LOCAL)
    private static func symbol<T>(_ name: String, as type: T.Type) -> T? {
        guard let library, let pointer = dlsym(library, name) else { return nil }
        return unsafeBitCast(pointer, to: type)
    }
    // The tested window-location entry point is exported by CoreGraphics. Its
    // presence is independent of the SkyLight features used for focus and hit testing.
    private static let setLocation = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "CGEventSetWindowLocation")
        .map { unsafeBitCast($0, to: SetLocation.self) }
    private static let setField = symbol("SLEventSetIntegerValueField", as: SetField.self)
    private static let mainConnection = symbol("CGSMainConnectionID", as: MainConnection.self)

    private typealias ReadEventMask = @convention(c) (UInt32, CGWindowID, UnsafeMutablePointer<UInt32>) -> Int32
    private static let readEventMask = symbol("SLSGetWindowEventMask", as: ReadEventMask.self)

    static func receivesMouseMoves(_ window: CGWindowID) -> Bool? {
        var mask: UInt32 = 0
        guard let mainConnection, let readEventMask, readEventMask(mainConnection(), window, &mask) == 0 else {
            return nil
        }
        return mask & (1 << CGEventType.mouseMoved.rawValue) != 0
    }

    // WindowServer's input hit respects pass-through/transparent surfaces;
    // front-to-back CGWindow rectangles alone do not. The independent public
    // fallback uses a system-wide AX hit, never a rectangle-based hit guess.
    private typealias FindWindow =
        @convention(c) (
            UInt32, UInt32, Int64, Int64, UnsafePointer<CGPoint>, UnsafeMutablePointer<CGPoint>,
            UnsafeMutablePointer<UInt32>, UnsafeMutablePointer<UInt32>
        ) -> Int32
    private static let findWindow = symbol("SLSFindWindowAndOwner", as: FindWindow.self)
    static func windowServerHit(at point: CGPoint) -> NativeInputWindowHit.WindowServer {
        guard let mainConnection, let findWindow else { return .unavailable }
        var point = point, local = CGPoint.zero, window: UInt32 = 0, owner: UInt32 = 0
        let status = findWindow(mainConnection(), 0, 1, 0, &point, &local, &window, &owner)
        guard status == 0 else { return .failed(status) }
        guard window != 0, owner != 0 else { return .noWindow }
        return .window(window)
    }

    static func inputWindowHit(
        at point: CGPoint, retained: WindowGeometry.WindowMapping? = nil, nativeWindow: AXUIElement? = nil
    ) -> NativeInputWindowHit {
        var element: AXUIElement?
        var result = NativeInputWindowHit.resolve(windowServerHit(at: point)) {
            let sample = NativeInputWindowQuery.sampleAccessibility(
                at: point, retained: retained, nativeWindow: nativeWindow)
            element = sample.element
            return sample.result
        }
        result.accessibilityElement = element
        return result
    }

    static func inputWindow(at point: CGPoint) -> CGWindowID? { inputWindowHit(at: point).windowID }

    static var capabilities: NativePointerCapabilities {
        .init(
            windowDirectedTransport: SyntheticFocusEvents.compatibilityEnabled && setLocation != nil,
            windowServerHit: mainConnection != nil && findWindow != nil)
    }

    private typealias ActualPID = @convention(c) (AXUIElement, UnsafeMutablePointer<pid_t>) -> Int32
    private typealias NativeWindow = @convention(c) (AXUIElement, UnsafeMutablePointer<CGWindowID>) -> Int32
    private static let accessibilityLibrary = dlopen(
        "/System/Library/Frameworks/ApplicationServices.framework/Frameworks/HIServices.framework/HIServices",
        RTLD_LAZY | RTLD_LOCAL)
    private static let actualPID: ActualPID? = accessibilityLibrary.flatMap { dlsym($0, "_AXUIElementGetActualPid") }
        .map { unsafeBitCast($0, to: ActualPID.self) }
    private static let nativeWindow: NativeWindow? = accessibilityLibrary.flatMap { dlsym($0, "_AXUIElementGetWindow") }
        .map { unsafeBitCast($0, to: NativeWindow.self) }

    /// An embedded view can expose AX in a different process from its keyboard
    /// receiver. Native view services receive their own events; WebView's host
    /// receives and forwards key events to its web renderer. Keep the event route
    /// and the AX service identity separate throughout validation.
    typealias KeyboardRecipient = NativeKeyboardRecipient

    static func nativeWindowID(_ element: AXUIElement) -> CGWindowID? {
        let (id, status) = readNativeWindowID(element)
        return status == 0 && id != 0 ? id : nil
    }

    static func readNativeWindowID(_ element: AXUIElement) -> (id: CGWindowID, status: Int32?) {
        AXMessaging.optionalObservation(element, unavailable: (id: CGWindowID(0), status: Int32?.none)) {
            var id: CGWindowID = 0
            let status = nativeWindow?(element, &id)
            return (id, status)
        }
    }

    static func accessibilityProcessID(_ element: AXUIElement) -> pid_t? {
        var pid: pid_t = 0
        return actualPID?(element, &pid) == 0 && pid > 0 ? pid : nil
    }

    /// Only follow the focused object and its real parents. Merely finding a
    /// WebArea somewhere in an application's tree does not identify its editor.
    static func hostedWebArea(_ focus: AXUIElement, in window: WindowGeometry.WindowMapping, actual expectedPID: pid_t)
        -> AXUIElement?
    {
        var current: AXUIElement? = focus, seen = [AXUIElement]()
        let deadline = ProcessInfo.processInfo.systemUptime + 0.2
        while let element = current, seen.count < 16, ProcessInfo.processInfo.systemUptime < deadline {
            guard !seen.contains(where: { CFEqual($0, element) }) else { return nil }
            seen.append(element)
            var role: CFTypeRef?, presented: pid_t = 0
            guard AXUIElementGetPid(element, &presented) == .success, presented == window.pid,
                AXUIElementCopyAttributeValue(element, kAXRoleAttribute as CFString, &role) == .success
            else { return nil }
            if role as? String == "AXWebArea" {
                var actual: pid_t = 0
                guard actualPID?(element, &actual) == 0, actual == expectedPID,
                    let owner = WindowGeometry.owningWindow(element, pid: window.pid, within: window),
                    WindowGeometry.matches(owner, window)
                else { return nil }
                return element
            }
            if [kAXWindowRole, kAXSheetRole, kAXApplicationRole].contains(role as? String ?? "") { return nil }
            var parent: CFTypeRef?
            guard AXUIElementCopyAttributeValue(element, kAXParentAttribute as CFString, &parent) == .success,
                let parent, CFGetTypeID(parent) == AXUIElementGetTypeID()
            else { return nil }
            current = unsafeDowncast(parent, to: AXUIElement.self)
        }
        return nil
    }

    static func keyboardRecipient(_ window: WindowGeometry.WindowMapping) throws -> KeyboardRecipient {
        try NativeKeyboardRecipient.resolve(window)
    }

    @MainActor static func postKey(_ event: CGEvent, to recipient: KeyboardRecipient) {
        setField!(event, 40, Int64(recipient.pid))
        setField!(event, 51, Int64(recipient.window ?? 0))
        let activity = NativeInputActivity.begin(
            device: .keyboard, transport: .process, mechanism: "CGEvent.postToPid", pid: recipient.pid,
            window: recipient.window, event: event, presenterPID: recipient.presenter)
        event.postToPid(recipient.pid)
        activity?.returned()
    }

    static func requireKeyboardRoute() throws {
        guard setField != nil, actualPID != nil else {
            throw DriverError(
                "process-addressed keyboard input is unavailable on this macOS version", code: .inputUnavailable)
        }
    }

    /// Native transport availability and the exact WindowServer owner are the
    /// mouse-route contract. Keyboard receiver checks belong to keyboard units.
    static func requirePointerRoute(window: WindowGeometry.WindowMapping) throws {
        guard capabilities.windowDirectedTransport else {
            throw NativePreparationUnavailable(description: "window-directed event transport is unavailable")
        }
        try requireWindowOwner(window)
    }

    static func requireWindowOwner(_ window: WindowGeometry.WindowMapping) throws {
        guard let info = WindowServerInfo.window(window.id),
            (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == window.pid
        else { throw DriverError("input window disappeared or changed owner", code: .staleTarget) }
    }

    static func keyboardPreparationIsCurrent(_ target: BackgroundTarget, window: WindowGeometry.WindowMapping) -> Bool {
        target.isForeground || SyntheticFocusCoordinator.shared.isCurrent(target, window: window, needsKeyWindow: true)
    }

    static func pointerPreparationIsCurrent(
        _ target: BackgroundTarget, window: WindowGeometry.WindowMapping, needsKeyWindow: Bool
    ) -> Bool {
        capabilities.windowDirectedTransport
            && SyntheticFocusCoordinator.shared.isCurrent(target, window: window, needsKeyWindow: needsKeyWindow)
    }

    /// Window-local event coordinates are separate from the fixed screen path.
    static func pointerLocation(_ point: CGPoint, window: WindowGeometry.WindowMapping) -> CGPoint {
        CGPoint(x: point.x - window.frame.minX, y: point.y - window.frame.minY)
    }

    static func addressPointerEvent(_ event: CGEvent, window: WindowGeometry.WindowMapping, point: CGPoint?) {
        // The standard integer-field setter can stamp even the private NSEvent window-number
        // field. Only the local-position stamp requires an optional exported function.
        event.setIntegerValueField(.eventTargetUnixProcessID, value: Int64(window.pid))
        event.setIntegerValueField(CGEventField(rawValue: 51)!, value: Int64(window.id))
        if let point {
            event.location = point
            event.setIntegerValueField(.mouseEventWindowUnderMousePointer, value: Int64(window.id))
            event.setIntegerValueField(.mouseEventWindowUnderMousePointerThatCanHandleThisEvent, value: Int64(window.id))
            let local = pointerLocation(point, window: window)
            setLocation!(event, local)
        }
    }

    /// The held pair's deadline runs independently of the main actor. Capture
    /// only its original process/window and the pure event-addressing function;
    /// never perform AX queries, acquire a new recipient, or post global input.
    static func dragReleasePoster(window: WindowGeometry.WindowMapping) throws -> @Sendable (CGEvent, () -> Void) -> Bool {
        try requirePointerRoute(window: window)
        guard let process = NativeProcessIdentity.read(window.pid), let setLocation else {
            throw DriverError("drag recipient disappeared", code: .staleTarget)
        }
        let id = window.id, pid = window.pid
        return { event, willPost in
            guard NativeProcessIdentity.read(pid) == process,
                  let row = WindowServerInfo.window(id),
                  (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid,
                  let bounds = row[kCGWindowBounds as String] as? NSDictionary,
                  let frame = CGRect(dictionaryRepresentation: bounds) else { return false }
            event.setIntegerValueField(.eventTargetUnixProcessID, value: Int64(pid))
            event.setIntegerValueField(CGEventField(rawValue: 51)!, value: Int64(id))
            event.setIntegerValueField(.mouseEventWindowUnderMousePointer, value: Int64(id))
            event.setIntegerValueField(.mouseEventWindowUnderMousePointerThatCanHandleThisEvent, value: Int64(id))
            setLocation(event, CGPoint(x: event.location.x - frame.minX, y: event.location.y - frame.minY))
            willPost()
            event.postToPid(pid)
            return true
        }
    }

    @MainActor static func post(
        _ event: CGEvent, window: WindowGeometry.WindowMapping, point: CGPoint? = nil,
        presenterPID: pid_t? = nil, presenterWindow: CGWindowID? = nil, sourceTime: CGEventTimestamp? = nil
    ) {
        event.timestamp = sourceTime ?? DispatchTime.now().uptimeNanoseconds
        addressPointerEvent(event, window: window, point: point)
        // One delivery, never duplicate through a second route after an uncertain result.
        let order: NativeInputActivity.WindowOrderScope =
            if let presenterWindow, let presenterPID, presenterWindow != window.id || presenterPID != window.pid {
                .hostedPointer(presenterWindow: presenterWindow)
            } else { .addressedWindow }
        let activity = NativeInputActivity.begin(
            device: .mouse, transport: .process, mechanism: "CGEvent.postToPid", pid: window.pid, window: window.id,
            event: event, presenterPID: presenterPID, windowOrderScope: order)
        let timed = activity != nil && NativeInputActivity.windowOrderDetailsEnabled
        let invokedAt = timed ? clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW) : nil
        event.postToPid(window.pid)
        let returnedAt = timed ? clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW) : nil
        activity?.returned(nativeInvokedAtNs: invokedAt, nativeReturnedAtNs: returnedAt)
    }
}
