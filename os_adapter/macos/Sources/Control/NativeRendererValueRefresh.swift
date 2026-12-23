// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// A covered editor can produce a frame before it publishes the new AX value.
/// This observation bounds the lease. It never verifies or repeats an edit.
@MainActor struct NativeRendererValueRefresh {
    let editor: AXUIElement
    let expected: String
    let deadline: TimeInterval

    func observe(in lease: PasteVisibilityLease) async throws {
        try await Self.waitForValue(expected, until: deadline, active: { lease.isActive }, read: { key, cutoff in
            try AXMessaging.read(editor, until: cutoff) { AXAccess.read(editor, key) }
        })
    }

    static func waitForValue(
        _ expected: String, until deadline: TimeInterval,
        active: () -> Bool, read: (String, TimeInterval) throws -> AXRead<CFTypeRef>?,
        now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        pause: (TimeInterval) async throws -> Void = { try await Task.sleep(for: .seconds($0)) }
    ) async throws {
        let cutoff = min(deadline, now() + 0.12)
        let limit = 64 * 1024
        // Omitted optional attributes are common. A messaging failure is
        // not evidence that a secure or large value is safe to materialize.
        func permits(_ key: String, _ allowed: (CFTypeRef) -> Bool) throws -> Bool {
            switch try read(key, cutoff) {
            case .value(let raw): return allowed(raw)
            case .unsupported, .unavailable(.noValue): return true
            default: return false
            }
        }
        guard active(), now() < cutoff, expected.utf16.count <= limit else { return }
        repeat {
            // The same object may change protection or become a different
            // control while the renderer publishes its next accessibility value.
            guard try read(kAXRoleAttribute, cutoff)?.value as? String == kAXTextAreaRole,
                try permits(kAXSubroleAttribute, { ($0 as? String).map { $0 != kAXSecureTextFieldSubrole } == true }),
                try permits("AXProtectedContent", { AXAccess.enabledValue($0) == false }),
                try permits(kAXNumberOfCharactersAttribute, { (0...limit).contains(($0 as? NSNumber)?.intValue ?? -1) }),
                active(), now() < cutoff
            else { return }
            try RequestDiagnostics.checkCancellation()
            guard let value = try read(kAXValueAttribute, cutoff)?.value as? String, value.utf16.count <= limit,
                !value.utf16.elementsEqual(expected.utf16) else { return }
            let remaining = cutoff - now()
            guard remaining > 0 else { return }
            try await pause(min(remaining, 0.016))
        } while active() && now() < cutoff
    }
}
