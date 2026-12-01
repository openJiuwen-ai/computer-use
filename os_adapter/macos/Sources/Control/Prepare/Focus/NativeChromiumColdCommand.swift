// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Operation-local preparation for a cold ordinary Electron document. An
/// addressed exterior press selects the window; the application may still
/// report no focused control even after its existing document starts receiving keys.
@MainActor final class NativeChromiumColdCommand {
    private struct RootFocus {
        let status: AXError
        let element: AXUIElement?

        init(_ root: AXUIElement, _ name: String) {
            var value: CFTypeRef?
            status = AXUIElementCopyAttributeValue(root, name as CFString, &value)
            if status == .success, let value, CFGetTypeID(value) == AXUIElementGetTypeID() {
                element = unsafeDowncast(value, to: AXUIElement.self)
            } else { element = nil }
        }

        func matches(_ original: AXUIElement) -> Bool { element.map { CFEqual($0, original) } == true }
    }

    static func cold(active: Bool?, main: AXError, focused: AXError, receiver: AXError) -> Bool {
        active == false && main == .noValue && focused == .noValue && receiver == .noValue
    }

    enum Origin: Equatable { case unreported, sibling(CGWindowID) }

    static func origin(active: Bool?, main: AXError, focused: AXError, receiver: AXError,
                       target: CGWindowID, verifiedPeer: () throws -> CGWindowID?) rethrows -> Origin? {
        if cold(active: active, main: main, focused: focused, receiver: receiver) { return .unreported }
        guard active == false, main == .success, focused == .success, receiver == .noValue,
            let peer = try verifiedPeer(), peer != 0, peer != target else { return nil }
        return .sibling(peer)
    }

    /// Use the AppKit window address and its base coordinate system. No
    /// pointer-hit, source, global location or device fields are overwritten.
    static func exteriorPair(window: CGWindowID, frame: CGRect) -> (CGEvent, CGEvent)? {
        guard window > 0, !frame.isEmpty else { return nil }
        let point = CGPoint(x: -1, y: -1)
        func event(_ type: NSEvent.EventType, number: Int) -> CGEvent? {
            guard let event = NSEvent.mouseEvent(with: type, location: point, modifierFlags: [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: Int(window), context: nil,
                eventNumber: number, clickCount: 1, pressure: 1)?.cgEvent,
                let native = NSEvent(cgEvent: event), native.type == type, native.windowNumber == Int(window),
                native.locationInWindow == point, !frame.contains(event.location)
            else { return nil }
            return event
        }
        guard let down = event(.leftMouseDown, number: 1), let up = event(.leftMouseUp, number: 2)
        else { return nil }
        return (down, up)
    }

    enum Foreground {
        case preparing(original: pid_t)
        case dispatching

        func accepts(_ current: pid_t?, target: pid_t) -> Bool {
            guard let current, current != target else { return false }
            switch self {
            case .preparing(let original): return current == original
            case .dispatching: return true
            }
        }
    }

    @MainActor private struct Proof {
        let process: NativeProcessIdentity
        let id: CGWindowID
        let window: AXUIElement
        let document: AXUIElement

        func matches(root: AXUIElement, foreground: Foreground) -> Bool {
            guard NativeProcessIdentity.read(process.pid) == process,
                foreground.accepts(NSWorkspace.shared.frontmostApplication?.processIdentifier, target: process.pid),
                BackgroundEvents.nativeWindowID(window) == id,
                RootFocus(root, kAXMainWindowAttribute).matches(window),
                RootFocus(root, kAXFocusedWindowAttribute).matches(window)
            else { return false }
            let receiver = RootFocus(root, kAXFocusedUIElementAttribute)
            guard receiver.status == .noValue || receiver.matches(document),
                BackgroundEvents.accessibilityProcessID(document) == process.pid,
                AXAccess.element(document, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
                AXAccess.read(document, kAXFocusedAttribute).value as? Bool == true,
                NativeChromiumDocumentFocus.acceptsFocus(
                    AXAccess.read(window, kAXFocusedUIElementAttribute), matching: document),
                NativeChromiumDocumentFocus.acceptsFocus(
                    AXAccess.read(document, kAXFocusedUIElementAttribute), matching: document)
            else { return false }
            return true
        }
    }
    /// A successful setter and a still-owned document are distinct facts.
    static func reassert(check: () throws -> Void, ready: () -> Bool, set: () throws -> AXError, retained: () -> Bool)
        throws -> Bool {
        try check()
        guard ready() else { return false }
        try RequestDiagnostics.checkCancellation()
        let status = try set()
        try check()
        return status == .success && retained()
    }

    private var prepared: Proof?
    func discard() { prepared = nil }

    /// Called only by the operation whose successful AX write established this
    /// document; subsequent application or sibling focus cannot inherit it.
    func validate(_ window: AXUIElement, pid: pid_t) throws {
        guard let proof = prepared else { return }
        let root = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(root, 0.06)
        guard proof.process.pid == pid, CFEqual(proof.window, window),
            proof.matches(root: root, foreground: .dispatching)
        else {
            throw DriverError("the original prepared command document changed before input", code: .staleTarget)
        }
    }

    func prepare(_ request: NativeFocusRequest) async throws -> Bool {
        prepared = nil
        let mapping = request.window, target = request.target
        guard request.preparesWindowCommand, let window = request.element,
            let process = target.capturedProcessIdentity, process.pid == mapping.pid,
            let front = NSWorkspace.shared.frontmostApplication?.processIdentifier, front != process.pid,
            BackgroundEvents.nativeWindowID(window) == mapping.id,
            AXAccess.read(window, kAXRoleAttribute).value as? String == kAXWindowRole,
            AXAccess.read(window, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
        else { return false }
        switch AXAccess.read(window, kAXModalAttribute) {
        case .value(let modal) where modal as? Bool == false: break
        case .unsupported, .unavailable(.noValue): break
        default: return false
        }
        let root = AXUIElementCreateApplication(process.pid)
        AXUIElementSetMessagingTimeout(root, 0.06)
        var firstPeer: AXUIElement?
        func origin() throws -> Origin? {
            let main = RootFocus(root, kAXMainWindowAttribute)
            let focused = RootFocus(root, kAXFocusedWindowAttribute)
            return try Self.origin(active: AXAccess.read(root, kAXFrontmostAttribute).value as? Bool,
                main: main.status, focused: focused.status, receiver: RootFocus(root, kAXFocusedUIElementAttribute).status,
                target: mapping.id) {
                guard let peer = main.element, focused.matches(peer),
                    let id = BackgroundEvents.nativeWindowID(peer), id != mapping.id,
                    BackgroundEvents.accessibilityProcessID(peer) == process.pid,
                    let row = WindowServerInfo.window(id), let actual = NativeInputWindowQuery.row(row),
                    actual.id == id, actual.pid == process.pid, row[kCGWindowLayer as String] as? Int == 0,
                    firstPeer.map({ CFEqual($0, peer) }) != false,
                    AXAccess.read(peer, kAXRoleAttribute).value as? String == kAXWindowRole,
                    AXAccess.read(peer, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
                    AXAccess.read(peer, kAXModalAttribute).value as? Bool == false,
                    AXAccess.read(window, kAXModalAttribute).value as? Bool == false else { return nil }
                // A window-only report does not exclude an editor in either document.
                let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.30)
                for candidate in [peer, window] {
                    guard let document = try NativeChromiumDocumentFocus.onlyDocument(in: candidate, deadline: deadline,
                        purpose: .coldCommand), BackgroundEvents.accessibilityProcessID(document) == process.pid,
                        AXAccess.element(document, kAXWindowAttribute).map({ CFEqual($0, candidate) }) == true,
                        NativeChromiumDocumentFocus.acceptsFocus(AXAccess.read(candidate, kAXFocusedUIElementAttribute), matching: document),
                        NativeChromiumDocumentFocus.acceptsFocus(AXAccess.read(document, kAXFocusedUIElementAttribute), matching: document)
                    else { return nil }
                }
                // Traversal can take time. Relatch the provider reports before the exterior press.
                guard RootFocus(root, kAXMainWindowAttribute).matches(peer), RootFocus(root, kAXFocusedWindowAttribute).matches(peer),
                    RootFocus(root, kAXFocusedUIElementAttribute).status == .noValue,
                    AXAccess.read(root, kAXFrontmostAttribute).value as? Bool == false else { return nil }
                firstPeer = peer
                return id
            }
        }
        func originalFrame() -> CGRect? {
            guard NSWorkspace.shared.frontmostApplication?.processIdentifier == front,
                let row = WindowServerInfo.window(mapping.id), row[kCGWindowLayer as String] as? Int == 0,
                let current = NativeInputWindowQuery.row(row),
                current.id == mapping.id, current.pid == process.pid, BackgroundEvents.nativeWindowID(window) == mapping.id
            else { return nil }
            let visible = row[kCGWindowIsOnscreen as String] as? Bool
                ?? WindowServerInfo.onScreenWindows()?.contains(mapping.id)
            return visible == true ? current.frame : nil
        }
        try request.check()
        guard let initial = try origin(),
            let originalDocument = try NativeChromiumDocumentFocus.onlyDocument(in: window,
                deadline: min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.30),
                purpose: .coldCommand),
            BackgroundEvents.accessibilityProcessID(originalDocument) == process.pid,
            AXAccess.element(originalDocument, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
            let frame = originalFrame(), let pair = Self.exteriorPair(window: mapping.id, frame: frame)
        else { return false }
        let detail = "window-directed exterior press"
        let press = PairedInput<CGEvent>(post: { event in
            event.timestamp = DispatchTime.now().uptimeNanoseconds
            let activity = NativeInputActivity.begin(device: .mouse, transport: .process, mechanism: detail,
                pid: process.pid, window: mapping.id, event: event, stage: .preparation)
            event.postToPid(process.pid)
            activity?.returned()
            if event.type == .leftMouseUp {
                request.onNativePreparation(.init(
                    kind: .windowSelection, phase: .returned, detail: detail, window: mapping.id))
            }
        }, canRelease: { NativeProcessIdentity.read(process.pid) == process }, skipped: request.onCleanupUnknown)
        let sent = try await press.run {
            try request.check()
            try target.validate(input: true)
            guard try origin() == initial, originalFrame() == frame else { return false }
            try RequestDiagnostics.checkCancellation()
            request.onPreparation(detail)
            request.onNativePreparation(.init(kind: .windowSelection, phase: .willSend, detail: detail, window: mapping.id))
            try press.press(pair.0, release: pair.1)
            try press.release()
            return true
        }
        guard sent else { return false }
        func selected() -> Bool {
            NSWorkspace.shared.frontmostApplication?.processIdentifier == front
                && RootFocus(root, kAXMainWindowAttribute).matches(window)
                && RootFocus(root, kAXFocusedWindowAttribute).matches(window)
                && RootFocus(root, kAXFocusedUIElementAttribute).status == .noValue
        }
        let now = { ProcessInfo.processInfo.systemUptime }
        let until = min(RequestDiagnostics.deadline ?? .infinity, now() + 0.20)
        while !selected() {
            try request.check()
            guard now() < until else { return false }
            try await Task.sleep(for: .milliseconds(10))
        }
        guard let document = try NativeChromiumDocumentFocus.onlyDocument(in: window,
            deadline: min(RequestDiagnostics.deadline ?? .infinity, now() + 0.30), purpose: .coldCommand),
            CFEqual(document, originalDocument)
        else { return false }
        let proof = Proof(process: process, id: mapping.id, window: window, document: document)
        let foreground = Foreground.preparing(original: front)
        let focusDetail = "reassert original web command document focus"
        let established = try Self.reassert(check: {
            try request.check()
            try target.validate(input: true)
        }, ready: {
            selected() && AXAccess.writable(document, kAXFocusedAttribute).value == true
                && proof.matches(root: root, foreground: foreground)
        }, set: {
            var called = false
            let remaining = (RequestDiagnostics.deadline ?? .infinity) - now()
            guard remaining > 0 else { throw RequestDeadlineExceeded() }
            let status = try AXMessaging.setAttributeValue(document, kAXFocusedAttribute as CFString, kCFBooleanTrue,
                window: mapping.id, timeout: min(AXMessaging.timeoutSeconds, Float(remaining))) {
                try RequestDiagnostics.checkCancellation()
                called = true
                request.onPreparation(focusDetail)
                request.onNativePreparation(.init(
                    kind: .receiverFocus, phase: .willSend, detail: focusDetail, window: mapping.id))
            }
            if called {
                request.onNativePreparation(.init(
                    kind: .receiverFocus, phase: .returned, detail: focusDetail, window: mapping.id))
            }
            return status
        }, retained: { proof.matches(root: root, foreground: foreground) })
        guard established else { return false }
        prepared = proof
        return true
    }
}
