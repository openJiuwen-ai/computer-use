// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// AppKit normally turns a system return to the user into a local
/// resignation. Reposting activation afterwards can raise the borrower
/// again. Keep just the existing local activity across our own return.
struct NativeActivityHandback: Codable {
    let borrower: NativeProcessIdentity
    let activity: [UInt32]
    enum Outcome: String, Codable {
        case unavailable, notObserved, resignationFiltered
        case unconfirmedReturn, otherEvent, otherSource, earlier, future, expired, ownershipLost
    }

    // On macOS 15 the process notification that becomes AppKit's
    // applicationDeactivated is Quartz type 19. The number limits the
    // subscription. AppKit must independently confirm the event's meaning.
    // Subscribe only to that type in the borrowing PID. Never subscribe
    // to keyboard or pointer input, or install a session-wide tap.
    static let resignation: UInt32 = 19

    /// Exists only in the short-lived activation helper, around one call.
    @MainActor final class Return {
        private let request: NativeActivityHandback
        private let original: NativeProcessIdentity
        private var tap: CFMachPort?
        private var source: CFRunLoopSource?
        private(set) var outcome: Outcome?
        var start: UInt64?
        private(set) var expires: UInt64?
        private var requestDeadline: TimeInterval = 0

        init(_ request: NativeActivityHandback, original: NativeProcessIdentity) {
            self.request = request
            self.original = original
        }

        func owns(_ foreground: pid_t, desktop: NativeForegroundResponsibility.Snapshot,
                  process: (pid_t) -> NativeProcessIdentity? = NativeProcessIdentity.read) -> Bool {
            let borrower = request.borrower
            return borrower.pid > 0 && original.pid != borrower.pid && desktop.foregroundPID == foreground
                && !request.activity.isEmpty && desktop.activity == request.activity
                && process(borrower.pid) == borrower && process(original.pid) == original
        }

        /// A positive takeover cancels only restitution. An unknown desktop
        /// or a missing tap just disables preservation, never the underlying call.
        func superseded(_ desktop: NativeForegroundResponsibility.Snapshot,
                        identity: (pid_t) -> NativeProcessIdentity?) -> Bool {
            if let front = desktop.foregroundPID, front != request.borrower.pid { return true }
            if let current = identity(request.borrower.pid), current != request.borrower { return true }
            return !request.activity.isEmpty && desktop.activity.count == request.activity.count
                && desktop.activity != request.activity
        }

        func install(on desktop: NativeForegroundResponsibility.Snapshot) {
            guard owns(request.borrower.pid, desktop: desktop),
                  let tap = CGEvent.tapCreateForPid(
                    pid: request.borrower.pid, place: .headInsertEventTap, options: .defaultTap,
                    eventsOfInterest: CGEventMask(1) << resignation,
                    callback: { _, type, event, context in
                        guard let context else { return Unmanaged.passUnretained(event) }
                        let keep = MainActor.assumeIsolated {
                            Unmanaged<Return>.fromOpaque(context).takeUnretainedValue().receive(type, event)
                        }
                        return keep ? nil : Unmanaged.passUnretained(event)
                    }, userInfo: Unmanaged.passUnretained(self).toOpaque())
            else { outcome = .unavailable; return }
            guard let source = CFMachPortCreateRunLoopSource(nil, tap, 0), CGEvent.tapIsEnabled(tap: tap) else {
                CFMachPortInvalidate(tap)
                outcome = .unavailable
                return
            }
            self.tap = tap
            self.source = source
            CFRunLoopAddSource(CFRunLoopGetMain(), source, .defaultMode)
        }

        func stop() {
            if let source { CFRunLoopRemoveSource(CFRunLoopGetMain(), source, .defaultMode) }
            if let tap { CFMachPortInvalidate(tap) }
            source = nil
            tap = nil
        }

        private func receive(_ type: CGEventType, _ event: CGEvent) -> Bool {
            let received = DispatchTime.now().uptimeNanoseconds
            guard type.rawValue == resignation else { outcome = .otherEvent; return false }
            return preserve(notification: NSEvent(cgEvent: event),
                            target: event.getIntegerValueField(.eventTargetUnixProcessID),
                            source: event.getIntegerValueField(.eventSourceUnixProcessID), timestamp: event.timestamp,
                            received: received) {
                self.owns(original.pid, desktop: NativeForegroundResponsibility.desktopSnapshot())
            }
        }

        // The first mismatch ends our authority. No later switch is eligible.
        func preserve(notification: NSEvent?, target: Int64, source: Int64, timestamp: UInt64, received: UInt64,
                      stillOwned: () -> Bool) -> Bool {
            guard outcome == nil else { return false }
            guard let start, let expires else { outcome = .unconfirmedReturn; return false }
            guard notification?.type == .appKitDefined, notification?.subtype == .applicationDeactivated
            else { outcome = .otherEvent; return false }
            guard target == request.borrower.pid, source == 0 else { outcome = .otherSource; return false }
            guard timestamp >= start else { outcome = .earlier; return false }
            guard received >= timestamp else { outcome = .future; return false }
            // A queued system event can reach this callback late when the
            // helper is descheduled. Bound its creation by the actual return
            // interval and its handling by the caller's remaining budget.
            guard timestamp < expires, Double(received) / 1e9 < requestDeadline else {
                outcome = .expired
                return false
            }
            guard stillOwned() else { outcome = .ownershipLost; return false }
            outcome = .resignationFiltered
            return true
        }

        // A synchronous activate() may occupy the main thread while the
        // notification queues. Its timestamp must follow invocation, but
        // the helper can only service its run loop after acceptance.
        func accepted(at now: UInt64, remaining: TimeInterval) {
            requestDeadline = Double(now) / 1e9 + max(0, remaining)
            expires = now + UInt64(max(0, min(remaining, 0.15)) * 1_000_000_000)
        }

        func finish(accepted: Bool, deadline: TimeInterval) -> Outcome {
            guard start != nil, let tap else { return .unavailable }
            guard accepted else { return .unconfirmedReturn }
            self.accepted(at: DispatchTime.now().uptimeNanoseconds, remaining: deadline - ProcessInfo.processInfo.systemUptime)
            while let expires, outcome == nil {
                let now = DispatchTime.now().uptimeNanoseconds
                guard now < expires, CGEvent.tapIsEnabled(tap: tap) else { break }
                CFRunLoopRunInMode(.defaultMode, Double(expires - now) / 1_000_000_000, true)
            }
            return outcome ?? .notObserved
        }
    }
}
