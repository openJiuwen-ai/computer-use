// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// One optional focus effect per replacement, even if inspection offers
/// another editor primitive. No requested text has been dispatched here.
@MainActor final class NativeSearchFieldPress {
    private(set) var attempted = false

    enum Result { case ready, skipped, observe }

    func prepare(
        _ probe: NativeReceiverFocusProbe, target: BackgroundTarget, wait: NativeReceiverWait,
        observeUntil: inout TimeInterval, verify: @MainActor () throws -> Bool,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void
    ) async throws -> NativeReceiverWait.Outcome {
        guard !attempted, !target.isForeground, let group = try probe.textGroup(for: .searchPress) else {
            return .unchanged
        }
        let observation = try await wait.observeHandoff(until: observeUntil, unchanged: probe.unchanged, verify: verify)
        guard observation == .unchanged else { return observation }

        let result = try await NativeForegroundRestorationScope.perform(
            target: target, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown
        ) {
            try perform(
                verify: verify,
                eligible: {
                    guard let current = try probe.textGroup(for: .searchPress), CFEqual(group, current) else {
                        return false
                    }
                    return try probe.unchanged() && !target.isForeground
                }, onPreparation: onPreparation,
                invoke: { send in
                    // Input diagnostics can take another AX snapshot. Recheck
                    // the receiver at the actual call boundary as well.
                    AXMessaging.performAction(
                        allowCall: { !target.isForeground && (try? probe.unchanged()) == true }, probe.field,
                        kAXPressAction as CFString, onCall: send)
                })
        }
        switch result {
        case .ready: return .ready
        case .skipped:
            if try verify() { return .ready }
            return try probe.unchanged() ? .unchanged : .unavailable
        case .observe:
            let sent = wait.now()
            observeUntil = sent + NativeReceiverWait.pressWindow
            let (result, end) = try await wait.poll(unchanged: probe.unchanged, verify: verify)
            guard result == .unchanged else { return result }
            let followUp = try await wait.observeHandoff(until: end, unchanged: probe.unchanged, verify: verify)
            if followUp == .ready { return .ready }
            return try verify() ? .ready : followUp
        }
    }

    func perform(
        verify: () throws -> Bool, eligible: () throws -> Bool, onPreparation: @escaping @MainActor (String) -> Void,
        invoke: (_ willSend: () -> Void) -> AXError
    ) throws -> Result {
        guard !attempted else { return .skipped }
        if try verify() { return .ready }
        guard try eligible() else { return .skipped }
        try RequestDiagnostics.checkCancellation()
        let detail = "native search field focus via AXPress"
        let status = invoke {
            attempted = true
            onPreparation(detail)
            NativeForegroundRestorationScope.current?.record(
                .init(kind: .receiverFocus, phase: .willSend, detail: detail, window: nil))
        }
        guard attempted else { return .skipped }
        NativeForegroundRestorationScope.current?.record(
            .init(kind: .receiverFocus, phase: .returned, detail: detail, window: nil))
        if status != .success { onPreparation("\(detail) returned AXError \(status.rawValue)") }
        // The provider may have acted even if its reply was lost. Never
        // submit another press or infer readiness from the return code.
        return status == .actionUnsupported || status == .notImplemented ? .skipped : .observe
    }
}
