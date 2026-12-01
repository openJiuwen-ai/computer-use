// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A completed paste can qualify one read of its exact window and receiver for additional
/// provider checks. It is evidence of event posting, never of an AX change.
@MainActor final class NativeRecentWindowPaste {
    struct Receipt {
        let receiver: AXUIElement
        let postedAt: TimeInterval
        let observerStamp: NativeAppObserver.Stamp?
    }

    private struct Target: Hashable {
        let scope: String
        let process: NativeProcessIdentity
        let window: CGWindowID
    }

    private static let maximumAge: TimeInterval = 4
    private static let capacity = 32
    private var pending: [Target: Receipt] = [:]

    func record(_ receipt: Receipt, scope: String, process: NativeProcessIdentity, window: CGWindowID) {
        expire(at: receipt.postedAt)
        pending[Target(scope: scope, process: process, window: window)] = receipt
        if pending.count > Self.capacity, let oldest = pending.min(by: { $0.value.postedAt < $1.value.postedAt }) {
            pending.removeValue(forKey: oldest.key)
        }
    }

    func consume(
        scope: String, process: NativeProcessIdentity, window: CGWindowID, receiver: AXUIElement, now: TimeInterval
    ) -> Receipt? {
        expire(at: now)
        let target = Target(scope: scope, process: process, window: window)
        guard let receipt = pending[target], receipt.postedAt <= now, CFEqual(receipt.receiver, receiver)
        else { return nil }
        return pending.removeValue(forKey: target)
    }

    func discard(scope: String, process: NativeProcessIdentity, window: CGWindowID) {
        pending.removeValue(forKey: Target(scope: scope, process: process, window: window))
    }

    func retire(_ scope: String) {
        pending = pending.filter { $0.key.scope != scope }
    }

    private func expire(at now: TimeInterval) {
        pending = pending.filter { now - $0.value.postedAt <= Self.maximumAge }
    }
}
