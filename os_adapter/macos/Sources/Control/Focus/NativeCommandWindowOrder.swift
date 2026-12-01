// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// A process-local notification can raise an ordinary document without
/// changing the user's active app or focused window. The command may need that
/// ordering to consume its key. Carry only a witnessed crossing across the
/// preparation/dispatch boundary, then settle it once the key pair has ended.
@MainActor final class NativeCommandWindowOrder {
    typealias Window = NativeWindowOrder.Window
    typealias Raise = @MainActor ([Window], TimeInterval, () throws -> Void, () -> Void) async -> Bool?
    let user: pid_t
    let owner: pid_t
    let window: CGWindowID
    private let original: [Window]
    private let sample: () -> [Window]?
    private let owned: () -> Bool
    private let raise: Raise
    private var expected: [Window]?
    private var activationChanged = false
    private var preKeyOrderUnknown = false
    var hasOutstandingCrossing: Bool { expected != nil && !activationChanged }


    init(user: pid_t, owner: pid_t, window: CGWindowID, original: [Window],
         sample: @escaping () -> [Window]?, owned: @escaping () -> Bool, raise: @escaping Raise) {
        self.user = user
        self.owner = owner
        self.window = window
        self.original = original
        self.sample = sample
        self.owned = owned
        self.raise = raise
    }

    static func capture(pid: pid_t, window: CGWindowID) -> NativeCommandWindowOrder? {
        guard let front = NSWorkspace.shared.frontmostApplication?.processIdentifier, front != pid,
            let rows = NativeUserWindowOrder.rows() else { return nil }
        let ordered = NativeUserWindowOrder.windows(rows)
        guard ordered.contains(where: { $0.pid == pid && $0.id == window }),
            let order = NativeUserWindowOrder.capture(pid: pid, front: front, ordered: ordered) else { return nil }
        return .init(user: front, owner: pid, window: window, original: ordered,
                     sample: { NativeUserWindowOrder.rows().map(NativeUserWindowOrder.windows) },
                     owned: order.stillOwned, raise: { prefix, deadline, check, onCall in
                         await order.restore(prefix, deadline: deadline, check: check, onCall: onCall)?.confirmed
                     })
    }

    func observeActivation(_ pid: pid_t) {
        if pid != user { activationChanged = true }
    }

    @discardableResult func observeBeforeInput() -> Bool {
        guard !activationChanged else { return false }
        guard let windows = sample(), let userWindow = original.first,
            let userIndex = windows.firstIndex(of: userWindow) else {
            preKeyOrderUnknown = true
            return false
        }
        if userIndex == 0 {
            preKeyOrderUnknown = false
            expected = nil
            return false
        }
        guard let prefix = NativeUserWindowOrder.expectedOrder(original: original, current: windows, owner: owner, opener: nil)
        else {
            preKeyOrderUnknown = true
            return false
        }
        preKeyOrderUnknown = false
        expected = prefix
        return true
    }

    func finish(deadline: TimeInterval, check: () throws -> Void, onCall: () -> Void)
        async -> NativeForegroundRestorationScope.Outcome {
        guard let prefix = expected else { return preKeyOrderUnknown ? .unknown : .notNeeded }
        expected = nil
        guard !activationChanged, owned() else { return .ownershipLost }
        guard (try? check()) != nil, let windows = sample() else { return .unknown }
        if windows.starts(with: prefix) { return .notNeeded }
        guard !preKeyOrderUnknown else { return .unknown }
        // A business key can create a different window or presentation. Never
        // infer the notification's crossing from the order after the key.
        guard NativeUserWindowOrder.expectedOrder(original: original, current: windows, owner: owner, opener: nil) == prefix
        else { return .retained }
        guard let restored = await raise(prefix, deadline, check, onCall) else {
            if (try? check()) != nil, activationChanged || !owned() { return .ownershipLost }
            return .unknown
        }
        return restored ? .restored : .unknown
    }
}
