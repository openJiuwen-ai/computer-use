// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

// The runner compiles the real collector's local reading callbacks and real
// AXAttributeReader. Only AX messaging configuration and provider latency are
// replaced: no accessibility permission or desktop mutation is needed.
@MainActor enum AXMessaging {
    static let timeoutSeconds: Float = 2
    static var timeouts = [ObjectIdentifier: Float]()

    @discardableResult static func configure(_ element: AXUIElement, timeout: Float = timeoutSeconds) -> AXError {
        timeouts[ObjectIdentifier(element)] = timeout
        return .success
    }

    static func optionalObservation<T>(_ element: AXUIElement, unavailable: T, _ request: () -> T) -> T {
        preconditionFailure("The probe must use the supplied AXAttributeReader API")
    }
}

struct ProbeResult {
    let elapsed: TimeInterval
    let timeout: Float
    let queried: Bool
    let value: String?
}

@main struct NativeReadProbeBudgetTest {
    @MainActor static func main() throws {
        let root = AXUIElementCreateApplication(getpid())
        let child = AXUIElementCreateApplication(getpid())
        let ordinary = try collectProbe(root, budgetSeconds: 0.1, sampleDelay: 0.16)
        print("ordinary getter: elapsed=\(ordinary.elapsed), timeout=\(ordinary.timeout)")
        precondition(ordinary.queried && ordinary.timeout > 0 && ordinary.timeout <= 0.1,
                     "ordinary probe inherited AX timeout=\(ordinary.timeout)s; getter elapsed=\(ordinary.elapsed)s")
        precondition(ordinary.elapsed < 0.15 && ordinary.value == nil,
                     "the 160ms synchronous getter was not bounded by the short observation")
        precondition(AXMessaging.timeouts[ObjectIdentifier(root)] == AXMessaging.timeoutSeconds,
                     "read-only timeout must be reset before later input")

        let ordinaryLong = try collectProbe(child, budgetSeconds: 5, sampleDelay: 0)
        precondition(ordinaryLong.timeout == AXMessaging.timeoutSeconds && ordinaryLong.value == "available",
                     "ordinary reads must retain the normal per-message ceiling with ample budget")
        let ordinaryEnough = try collectProbe(child, budgetSeconds: 0.5, sampleDelay: 0.16)
        precondition(ordinaryEnough.value == "available" && ordinaryEnough.timeout > 0.16,
                     "a normal read with sufficient time must not inherit the probe's 100ms policy")

        let anchored = try collectProbe(root, budgetSeconds: 0.5, anchoredRoot: true, sampleDelay: 0)
        precondition(abs(anchored.timeout - 0.045) < 0.001, "anchored reads keep the smaller existing ceiling")
        let branch = try collectProbe(root, budgetSeconds: 0.5, branchSeconds: 0.02, sampleDelay: 0)
        precondition(branch.timeout > 0 && branch.timeout <= 0.02, "branch deadline remains authoritative")
        let expired = try collectProbe(root, budgetSeconds: 0, sampleDelay: 0.16)
        precondition(!expired.queried, "an expired observation cannot enter a new getter")
        print("NativeReadProbeBudget: short ordinary, default ceiling, sufficient budget, anchored, branch and expiry passed")
    }
}
