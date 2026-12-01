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
            }
            // Get/set support can differ. A failed read is not permission to
            // select the legacy route; only the setter's explicit rejection is.
            if status != .attributeUnsupported {
                return Outcome(kind: .requestReturned, attribute: attribute, writeStatus: status)
            }
        }
        return Outcome(kind: .unsupported, attribute: .enhanced, writeStatus: .attributeUnsupported)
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
