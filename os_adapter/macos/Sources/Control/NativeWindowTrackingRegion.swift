// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreGraphics

/// The number in a WindowServer crossing identifies the window's AppKit
/// tracking region. View-local tracking objects and synthetic packets do not.
struct NativeTrackingCrossing {
    typealias StationaryHit = @MainActor (CGPoint) -> NativeInputWindowHit.WindowServer

    private var initialHitTime: CGEventTimestamp?

    init(initialHitTime: CGEventTimestamp? = nil) { self.initialHitTime = initialHitTime }

    private var entered: UInt32?
    private(set) var region: UInt32?

    func replaced(_ number: UInt32) -> Bool {
        (entered ?? region).map { $0 != number } ?? false
    }

    mutating func observe(entering: Bool, number: Int, leftInitialWindow: Bool = false) {
        initialHitTime = nil
        guard let tag = UInt32(exactly: number), tag != 0 else {
            self = Self()
            return
        }
        if entering {
            region = nil
            entered = tag
        } else {
            region = (entered == tag || leftInitialWindow) ? tag : nil
            entered = nil
        }
    }

    /// Check the current hit only if the physical pointer is still at the sampled point.
    /// The WindowServer hit accounts for transparent and click-through windows.
    @MainActor static func hitAtStationaryPointer(_ point: CGPoint) -> NativeInputWindowHit.WindowServer {
        guard CGEvent(source: nil)?.location == point else { return .unavailable }
        return BackgroundEvents.windowServerHit(at: point)
    }

    struct Packet {
        let window: CGWindowID
        let entering: Bool
        let number: Int
        let point: CGPoint
        let time: CGEventTimestamp
    }

    @MainActor static func packet(_ type: CGEventType, _ event: CGEvent, pid: pid_t) -> Packet? {
        // Tracking packets have no reliable mouse-under-window fields. A
        // naturally annotated crossing has source PID zero; our posted NSEvent
        // carries the driver's source PID even with the same tag and window.
        let entering = type.rawValue == 8
        guard entering || type.rawValue == 9,
            event.getIntegerValueField(.eventSourceUnixProcessID) == 0,
            event.getIntegerValueField(.eventTargetUnixProcessID) == Int64(pid),
            let native = NSEvent(cgEvent: event), let window = CGWindowID(exactly: native.windowNumber), window != 0,
            native.type == (entering ? .mouseEntered : .mouseExited)
        else { return nil }
        return Packet(window: window, entering: entering, number: native.trackingNumber,
                      point: event.location, time: event.timestamp)
    }

    @MainActor mutating func record(
        _ packet: Packet, currentHit: StationaryHit = NativeTrackingCrossing.hitAtStationaryPointer
    ) {
        // The tap may have queued an event before the initial hit was sampled.
        if let initialHitTime, packet.time < initialHitTime { return }

        let leftInitialWindow: Bool
        if !packet.entering, initialHitTime != nil {
            // A natural exit carries the triggering point, which can differ from the initial hit.
            switch currentHit(packet.point) {
            case .window(let hit): leftInitialWindow = hit != packet.window
            case .noWindow: leftInitialWindow = true
            case .unavailable, .failed: leftInitialWindow = false
            }
        } else { leftInitialWindow = false }
        observe(entering: packet.entering, number: packet.number, leftInitialWindow: leftInitialWindow)
    }

    @MainActor mutating func record(
        _ type: CGEventType, _ event: CGEvent, pid: pid_t, window: CGWindowID,
        currentHit: StationaryHit = NativeTrackingCrossing.hitAtStationaryPointer
    ) {
        if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
            self = .init()
            return
        }
        guard let packet = Self.packet(type, event, pid: pid), packet.window == window else { return }
        record(packet, currentHit: currentHit)
    }
}

/// A passive tap per process samples only native crossings of windows already
/// addressed by this driver. Its lifetime ends with the sharing session.
@MainActor final class NativeWindowTrackingRegion {
    typealias Receive = @MainActor (CGEventType, CGEvent) -> Void

    struct Tap {
        let isEnabled: () -> Bool
        let invalidate: () -> Void
    }

    struct Services {
        var installTap: @MainActor (pid_t, @escaping Receive) -> Tap? = NativeWindowTrackingRegion.installTap
        var pointerLocation: @MainActor () -> CGPoint? = { CGEvent(source: nil)?.location }
        var windowOwners: @MainActor () -> [CGWindowID: pid_t]? = NativeWindowTrackingRegion.windowOwners
        var stationaryHit: NativeTrackingCrossing.StationaryHit = NativeTrackingCrossing.hitAtStationaryPointer
    }

    private final class Callback {
        let receive: Receive

        init(_ receive: @escaping Receive) {
            self.receive = receive
        }
    }

    private static func installTap(_ pid: pid_t, receive: @escaping Receive) -> Tap? {
        let callback = Callback(receive)
        let mask = (CGEventMask(1) << 8) | (CGEventMask(1) << 9)
        guard let tap = CGEvent.tapCreateForPid(pid: pid, place: .headInsertEventTap, options: .listenOnly,
            eventsOfInterest: mask, callback: { _, type, event, context in
                if let context {
                    MainActor.assumeIsolated {
                        let callback = Unmanaged<Callback>.fromOpaque(context).takeUnretainedValue()
                        callback.receive(type, event)
                    }
                }
                return Unmanaged.passUnretained(event)
            }, userInfo: Unmanaged.passUnretained(callback).toOpaque())
        else { return nil }
        guard let source = CFMachPortCreateRunLoopSource(nil, tap, 0) else {
            CFMachPortInvalidate(tap)
            return nil
        }
        CFRunLoopAddSource(CFRunLoopGetMain(), source, .commonModes)
        return Tap(isEnabled: { CGEvent.tapIsEnabled(tap: tap) }, invalidate: {
            withExtendedLifetime(callback) {
                CFRunLoopRemoveSource(CFRunLoopGetMain(), source, .commonModes)
                CFMachPortInvalidate(tap)
            }
        })
    }

    private static func windowOwners() -> [CGWindowID: pid_t]? {
        // A filtered on-screen list can omit a hidden or minimized live window.
        guard let rows = CGWindowListCopyWindowInfo(.optionAll, kCGNullWindowID) as? [[String: Any]]
        else { return nil }
        var owners = [CGWindowID: pid_t]()
        for row in rows {
            guard let id = (row[kCGWindowNumber as String] as? NSNumber)?.uint32Value,
                let pid = (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value
            else { return nil }
            if let previous = owners.updateValue(pid, forKey: id), previous != pid { return nil }
        }
        return owners
    }

    private final class WindowWatch {
        var crossing = NativeTrackingCrossing()
        var ended = false
    }

    private final class ProcessWatch {
        let owner: NativeProcessIdentity
        var documents: [CGWindowID: WindowWatch] = [:]
        var tap: Tap?

        init(owner: NativeProcessIdentity) {
            self.owner = owner
        }

        @MainActor func receive(_ type: CGEventType, _ event: CGEvent, stationaryHit: NativeTrackingCrossing.StationaryHit) {
            if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
                documents.values.forEach { $0.crossing = .init() }
                return
            }
            guard let packet = NativeTrackingCrossing.packet(type, event, pid: owner.pid),
                let watched = documents[packet.window]
            else { return }
            watched.crossing.record(packet, currentHit: stationaryHit)
        }

        func retire(_ id: CGWindowID) {
            let window = documents.removeValue(forKey: id)
            window?.ended = true
        }

        func stop() {
            tap?.invalidate()
            tap = nil
            documents.values.forEach { $0.crossing = .init() }
        }
    }

    static let shared = NativeWindowTrackingRegion()
    private static let processLimit = 8
    // Match the maximum surface entries in one native application directory.
    private static let documentLimit = 512
    private var processes = [ProcessWatch]()
    private let services: Services

    init(services: Services = Services()) {
        self.services = services
    }

    private func activeWindow(_ owner: NativeProcessIdentity, window: CGWindowID) -> WindowWatch? {
        guard let process = processes.first(where: { $0.owner == owner }),
            process.tap?.isEnabled() == true else { return nil }
        return process.documents[window]
    }

    func observedRegion(_ owner: NativeProcessIdentity, window: CGWindowID) -> UInt32? {
        activeWindow(owner, window: window)?.crossing.region
    }

    func observeDocument(_ app: NSRunningApplication, window: WindowGeometry.WindowMapping) {
        guard window.pid == app.processIdentifier,
            let owner = NativeProcessIdentity.read(window.pid) else { return }
        observe(owner, window: window.id)
    }

    func observe(_ owner: NativeProcessIdentity, window: CGWindowID) {
        guard window != 0 else { return }
        // Callers already bound an exact native window. This new positive
        // owner supersedes a prior claimant, even if the new tap cannot start.
        processes.removeAll { other in
            guard other.owner != owner else { return false }
            if other.owner.pid == owner.pid {
                other.stop()
                return true
            }
            other.retire(window)
            if !other.documents.isEmpty { return false }
            other.stop()
            return true
        }
        let existingIndex = processes.firstIndex { $0.owner == owner }
        let existing = existingIndex.map { processes.remove(at: $0) }
        let resumesExistingTap = existing?.tap?.isEnabled() == true
        let watch: ProcessWatch
        if let existing, resumesExistingTap {
            watch = existing
        } else {
            existing?.stop()
            watch = ProcessWatch(owner: owner)
            // Reset evidence across the gap. Keep each exact window address and
            // its paired cleanup even when the next attachment fails.
            if let existing { watch.documents = existing.documents }
            watch.tap = services.installTap(owner.pid, { [weak watch, stationaryHit = services.stationaryHit] type, event in
                watch?.receive(type, event, stationaryHit: stationaryHit)
            })
        }

        let newAddress = watch.documents[window] == nil
        if newAddress {
            if watch.documents.count == Self.documentLimit, let owners = services.windowOwners() {
                let ended = watch.documents.keys.filter { owners[$0] != owner.pid }
                for id in ended { watch.retire(id) }
            }
            // When absolute capacity is reached without a proven end, keep
            // every registered live document. Only a new optional watch waits.
            if watch.documents.count < Self.documentLimit {
                watch.documents[window] = WindowWatch()
            }
        }
        // Attaching a tap starts observation of every registered address at
        // once. The stationary hit can belong to any one of those windows.
        if watch.tap != nil, !resumesExistingTap || (newAddress && watch.documents[window] != nil),
            let point = services.pointerLocation(), case .window(let hit) = services.stationaryHit(point),
            !resumesExistingTap || hit == window, let document = watch.documents[hit] {
            document.crossing = .init(initialHitTime: DispatchTime.now().uptimeNanoseconds)
        }
        if processes.count == Self.processLimit {
            if let inactive = processes.firstIndex(where: { $0.tap?.isEnabled() != true }) {
                processes.remove(at: inactive).stop()
            } else if watch.tap != nil {
                processes.removeFirst().stop()
            } else { return } // A pending address cannot displace a live tap.
        }
        processes.append(watch)
    }

    func stop() {
        for process in processes { process.stop() }
        processes.removeAll()
    }

    struct Drag {
        let window: CGWindowID
        /// Whether the paired exit was submitted. The app's consumption is not observable here.
        let finish: @MainActor (CGPoint) -> Bool

        @MainActor func awaitRegistration(until deadline: TimeInterval) async throws {
            let limit = min(deadline, ProcessInfo.processInfo.systemUptime + 0.12)
            while ProcessInfo.processInfo.systemUptime < limit {
                try RequestDiagnostics.checkCancellation()
                if BackgroundEvents.receivesMouseMoves(window) == true { return }
                let remaining = limit - ProcessInfo.processInfo.systemUptime
                if remaining > 0 { try await Task.sleep(for: .seconds(min(0.008, remaining))) }
            }
        }
    }

    static func canPrepareDragAwayFromPhysicalPointer(
        _ window: CGWindowID, startHit: CGWindowID?, physicalHit: NativeInputWindowHit
    ) -> Bool {
        // The requested start may be exposed even though the physical pointer
        // is elsewhere and the window has no active movement registration.
        guard startHit != nil else { return false }
        return physicalHitIsOutside(window, physicalHit)
    }

    static func canFinishDragAwayFromPhysicalPointer(
        _ window: CGWindowID, livePointer: CGPoint?, hitAt: (CGPoint) -> NativeInputWindowHit
    ) -> Bool {
        // A synthetic exit must not cancel tracking the user acquired while dragging.
        guard let livePointer else { return false }
        return physicalHitIsOutside(window, hitAt(livePointer))
    }

    private static func physicalHitIsOutside(_ window: CGWindowID, _ physicalHit: NativeInputWindowHit) -> Bool {
        // Only a confirmed empty hit can establish separation without a window ID.
        if physicalHit.windowServer == .noWindow { return true }
        guard let hitWindow = physicalHit.windowID else { return false }
        return hitWindow != window
    }

    static func validateDragPreparation(
        until deadline: TimeInterval,
        uptime: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        check: () throws -> Bool
    ) rethrows -> Bool {
        guard uptime() < deadline else { return false }
        return try check() && uptime() < deadline
    }

    func beginDrag(_ window: WindowGeometry.WindowMapping, process: NativeProcessIdentity, at point: CGPoint,
                   until deadline: TimeInterval, stillTarget: () throws -> Bool, record: (String) throws -> Void) throws -> Drag? {
        guard let watch = activeWindow(process, window: window.id), let tag = watch.crossing.region,
            BackgroundEvents.receivesMouseMoves(window.id) == false,
            NSWorkspace.shared.frontmostApplication?.processIdentifier != process.pid,
            let cursor = CGEvent(source: nil)?.location,
            Self.canPrepareDragAwayFromPhysicalPointer(
                window.id, startHit: BackgroundEvents.inputWindow(at: point),
                physicalHit: BackgroundEvents.inputWindowHit(at: cursor))
        else { return nil }
        let local = CGPoint(x: point.x - window.frame.minX, y: window.frame.maxY - point.y)
        func event(_ type: NSEvent.EventType) -> CGEvent? {
            NSEvent.enterExitEvent(with: type, location: local, modifierFlags: [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: Int(window.id), context: nil,
                eventNumber: 0, trackingNumber: Int(tag), userData: nil)?.cgEvent
        }
        guard let enter = event(.mouseEntered), let exit = event(.mouseExited) else { return nil }
        guard try Self.validateDragPreparation(until: deadline, check: {
            try stillTarget() && watch.crossing.region == tag
        }) else { return nil }
        try record("enter the addressed window's observed tracking region")
        NativeInputActivity.$stage.withValue(.preparation) {
            BackgroundEvents.post(enter, window: window, point: point, presenterPID: process.pid)
        }
        return Drag(window: window.id) { lastPoint in
            // Entry itself can change tracking readiness. Its matching exit
            // belongs to the captured region, even when that readiness expired.
            let currentOwner = (WindowServerInfo.window(window.id)?[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value
            let regionReplaced = watch.crossing.replaced(tag)
                || self.activeWindow(process, window: window.id)?.crossing.replaced(tag) == true
            if !watch.ended, !regionReplaced, NativeProcessIdentity.read(process.pid) == process,
                currentOwner == process.pid,
                Self.canFinishDragAwayFromPhysicalPointer(
                    window.id, livePointer: self.services.pointerLocation(),
                    hitAt: { BackgroundEvents.inputWindowHit(at: $0) })
            {
                NativeInputActivity.$stage.withValue(.cleanup) {
                    BackgroundEvents.post(exit, window: window, point: lastPoint, presenterPID: process.pid)
                }
                return true
            } else {
                diagnose(["kind": "tracking_exit_unavailable", "window": window.id, "regionReplaced": regionReplaced,
                    "windowEnded": watch.ended, "windowOwner": currentOwner as Any? ?? NSNull(),
                    "originalProcess": NativeProcessIdentity.read(process.pid) == process])
                return false
            }
        }
    }
}
