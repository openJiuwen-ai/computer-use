// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// A single accepted focus write in one text operation. Only retain it
/// after the original route observed a stable, different local receiver.
/// No readiness, selection or delivery decision crosses the route boundary.
@MainActor final class NativeReceiverFocusHandoff {
    struct Attempt {
        let probe: NativeReceiverFocusProbe
        let foreground: Bool
        var observeUntil: TimeInterval
    }

    private var pending: Attempt?

    func discard() { pending = nil }

    func retain(_ attempt: Attempt) { pending = attempt }

    /// The keyboard unit already sampled these facts before local activation.
    /// A later matching sample cannot undo a witnessed change of receiver.
    func observe(_ state: NativeReceiverSnapshot) {
        guard let pending else { return }
        guard state.localApplicationActive == true, state.foreground == pending.foreground, state.rawLocalFocus == true,
            let focus = state.focus, CFEqual(focus, pending.probe.previous), let window = state.window,
            CFEqual(window, pending.probe.window)
        else {
            discard()
            return
        }
    }

    func take(root: AXUIElement, window: AXUIElement, field: AXUIElement, foreground: Bool) -> Attempt? {
        defer { discard() }
        guard let pending, pending.foreground == foreground, CFEqual(pending.probe.root, root),
            CFEqual(pending.probe.window, window), CFEqual(pending.probe.field, field)
        else { return nil }
        return pending
    }
}
