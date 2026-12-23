// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Ask a lazy accessibility provider to publish its UI. This changes only the
/// provider's opt-in attribute: it does not activate an app, move focus, start
/// VoiceOver, or promise that the subsequent tree is complete.
@MainActor final class AccessibilityActivation {
    enum Attribute: String {
        case manual = "AXManualAccessibility"
        case enhanced = "AXEnhancedUserInterface"
    }

    struct Outcome: Equatable {
        enum Kind: String {
            case alreadyEnabled
            case requestReturned
            case unsupported
            case alreadyAttempted
            case processUnavailable
        }
        let kind: Kind
        var attribute: Attribute? = nil
        /// A setter returning success is still only provider acknowledgement.
        /// cannotComplete may also follow an effective write; never replay it.
        var writeStatus: AXError? = nil
    }

    // Keep only the latest observed lifetime per PID. Restarted/reused PIDs must
    // not inherit an attempt, while reparenting the same process changes none.
    private struct Attempt {
        let process: NativeProcessIdentity
        var manualAcknowledgedAt: TimeInterval? = nil
        var enhancedRequestedAt: TimeInterval? = nil
    }
    private var attempted: [pid_t: Attempt] = [:]

    func ensure(_ app: NSRunningApplication) -> Outcome {
        guard !app.isTerminated, let process = NativeProcessIdentity.read(app.processIdentifier) else {
            return Outcome(kind: .processUnavailable)
        }
        let element = AXUIElementCreateApplication(process.pid)
        AXUIElementSetMessagingTimeout(element, 0.3)
        return request(
            process, isCurrent: { !app.isTerminated && NativeProcessIdentity.read(process.pid) == process },
            readEnabled: { attribute in
                var value: CFTypeRef?
                guard AXUIElementCopyAttributeValue(element, attribute.rawValue as CFString, &value) == .success,
                    let value, CFGetTypeID(value) == CFBooleanGetTypeID()
                else { return nil }
                // CFGetTypeID establishes the bridged native type before this conversion.
                // swiftlint:disable:next force_cast
                return CFBooleanGetValue((value as! CFBoolean))
            },
            writeEnabled: { attribute in
                AXUIElementSetAttributeValue(element, attribute.rawValue as CFString, kCFBooleanTrue)
            })
    }

    /// Injectable native operations keep request ordering, ambiguous errors and
    /// process-lifetime suppression testable without operating anyone's apps.
    func request(
        _ process: NativeProcessIdentity, isCurrent: () -> Bool, readEnabled: (Attribute) -> Bool?,
        writeEnabled: (Attribute) -> AXError, now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
    ) -> Outcome {
        guard isCurrent() else { return Outcome(kind: .processUnavailable) }
        guard attempted[process.pid]?.process != process else { return Outcome(kind: .alreadyAttempted) }
        // Remember the attempt, not just success. In particular cannotComplete
        // is not proof of no effect and must not trigger repeated opt-in writes.
        attempted[process.pid] = Attempt(process: process)
        for attribute in [Attribute.manual, .enhanced] {
            guard isCurrent() else { return Outcome(kind: .processUnavailable) }
            let enabled = readEnabled(attribute)
            guard isCurrent() else { return Outcome(kind: .processUnavailable) }
            if enabled == true { return Outcome(kind: .alreadyEnabled, attribute: attribute) }
            let activity = NativeInputActivity.begin(
                device: .element, transport: .accessibility, mechanism: attribute.rawValue,
                pid: process.pid, stage: .preparation)
            let status = writeEnabled(attribute)
            activity?.returned(status: Int(status.rawValue))
            if attribute == .manual, status == .success, attempted[process.pid]?.process == process {
                attempted[process.pid]?.manualAcknowledgedAt = now()
            } else if attribute == .enhanced, status == .notImplemented || status == .success,
                attempted[process.pid]?.process == process
            {
                // Some web providers queue a mode change and still return the
                // superclass error. Remember timing only, never input readiness.
                attempted[process.pid]?.enhancedRequestedAt = now()
            }
            // Get/set support can differ. A failed read is not permission to
            // select the legacy route; only the setter's explicit rejection is.
            if status != .attributeUnsupported {
                return Outcome(kind: .requestReturned, attribute: attribute, writeStatus: status)
            }
        }
        return Outcome(kind: .unsupported, attribute: .enhanced, writeStatus: .attributeUnsupported)
    }

    /// A reduced web provider can expose a real control and its label but
    /// publish neither the toggle value nor its action until full mode starts.
    /// Only this first interval, this process and a complete action catalogue
    /// justify refreshing. A short request keeps its original facts.
    func pendingWebRead(
        _ sample: NativeCollectedObservation, pid: pid_t, startedAt: TimeInterval,
        now: TimeInterval, deadline: TimeInterval
    ) -> (process: NativeProcessIdentity, readyAt: TimeInterval)? {
        guard let attempt = attempted[pid], let requestedAt = attempt.enhancedRequestedAt else { return nil }
        // Chromium posts the complete accessibility mode update after a
        // two-second debounce. Allow one renderer turn after that transition.
        let readyAt = requestedAt + 2.1
        guard startedAt < readyAt, max(now, readyAt) + Self.refreshReserve(now - startedAt) < deadline,
            Self.reducedWebToggle(sample)
        else { return nil }
        return (attempt.process, readyAt)
    }

    private static func reducedWebToggle(_ sample: NativeCollectedObservation) -> Bool {
        guard let root = sample.nodes.first, sample.roots.first == root.id,
            root.values[kAXRoleAttribute] as? String == kAXWindowRole,
            sample.nodes.contains(where: { $0.values[kAXRoleAttribute] as? String == "AXWebArea" }),
            sample.nodes.contains(where: { node in
                guard let role = node.values[kAXRoleAttribute] as? String,
                    role == kAXCheckBoxRole || role == kAXRadioButtonRole,
                    node.values[kAXEnabledAttribute] as? Bool == true, node.values[kAXValueAttribute] as? String == "",
                    node.actions["state"] as? String == "complete", let actions = node.actions["items"] as? [[String: Any]],
                    !actions.contains(where: { $0["name"] as? String == kAXPressAction })
                else { return false }
                return node.extra.contains { property in
                    guard case .catalogue(let names) = property else { return false }
                    return names.contains("ChromeAXNodeId") && names.contains(kAXValueAttribute)
                }
            })
        else { return false }
        return true
    }

    private static func refreshReserve(_ initialDuration: TimeInterval) -> TimeInterval {
        // A complete tree may cost more than its initial reduced counterpart.
        max(0.5, 2 * initialDuration)
    }

    func settlePendingWebRead(
        _ sample: NativeCollectedObservation, pid: pid_t, startedAt: TimeInterval, deadline: TimeInterval,
        now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        sleep: @MainActor (TimeInterval) async throws -> Void = { try await Task.sleep(for: .seconds($0)) },
        identify: (pid_t) -> NativeProcessIdentity? = { NativeProcessIdentity.read($0) },
        check: @MainActor () throws -> Void,
        refresh: @MainActor () async throws -> NativeCollectedObservation
    ) async throws -> NativeCollectedObservation {
        let completedAt = now()
        guard let pending = pendingWebRead(sample, pid: pid, startedAt: startedAt, now: completedAt, deadline: deadline)
        else { return sample }
        var current = sample
        var reserve = Self.refreshReserve(completedAt - startedAt)
        // A queued mode change and the renderer's publication are separate.
        // Only an unchanged reduced signature permits one later sample.
        for (index, earliest) in [pending.readyAt, pending.readyAt + 0.25].enumerated() {
            guard max(earliest, now()) + reserve < deadline else { break }
            try check()
            let wait = earliest - now()
            if NativeMetrics.spansEnabled {
                diagnose(["kind": "web_toggle_provider_settle", "pid": pid,
                          "sample": index + 1, "remainingMs": max(0, wait) * 1000])
            }
            if wait > 0 { try await sleep(wait) }
            try check()
            let start = now()
            guard start + reserve < deadline, let actual = identify(pid) else { break }
            guard actual == pending.process else {
                throw DriverError("the original web observation has expired", code: .staleTarget)
            }
            current = try await refresh()
            guard index == 0, current.surface == sample.surface, current.roots == sample.roots,
                Self.reducedWebToggle(current) else { break }
            reserve = max(reserve, Self.refreshReserve(now() - start))
        }
        return current
    }

    func manualActivationReadyAt(_ process: NativeProcessIdentity) -> TimeInterval? {
        guard let attempt = attempted[process.pid], attempt.process == process,
            let acknowledgedAt = attempt.manualAcknowledgedAt
        else { return nil }
        // Electron debounces its app-level manual mode for two seconds. Give
        // the renderer a queue turn after the mode request can take effect.
        return acknowledgedAt + 2.1
    }

    /// Electron's reduced tree can advertise AXPress before the renderer can
    /// consume it. Only a selected press on a proved Web node waits for this
    /// session's pending provider initialization. This issues no mode writes.
    func settlePendingWebPress(
        application: NSRunningApplication, element: AXUIElement, check: @MainActor () throws -> Void
    ) async throws {
        guard let process = NativeProcessIdentity.read(application.processIdentifier),
            let readyAt = manualActivationReadyAt(process), ProcessInfo.processInfo.systemUptime < readyAt,
            try NativeSelectedTextProviderQualification.sampleChromiumWeb(element: element)?.actualPID == process.pid
        else { return }
        try check()
        let remaining = readyAt - ProcessInfo.processInfo.systemUptime
        if remaining > 0 {
            diagnose(["kind": "web_press_provider_settle", "pid": process.pid, "remainingMs": remaining * 1000])
            try await Task.sleep(for: .seconds(remaining))
        }
        try check()
        guard NativeProcessIdentity.read(process.pid) == process else {
            throw DriverError("the original press provider changed while initializing", code: .staleTarget)
        }
    }
}
