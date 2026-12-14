// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics

/// An owned drag outlives a write operation. Its initial tracking packet can repeat the down point.
struct AgentPointerHold {
    private(set) var owner: UInt64?
    private var start = CGPoint.zero
    private var downAt = 0.0
    private var moved = false

    mutating func begin(_ generation: UInt64, at point: CGPoint, now: Double) {
        owner = generation
        start = point
        downAt = now
        moved = false
    }

    mutating func move(_ generation: UInt64, to point: CGPoint) {
        if owner == generation && point != start { moved = true }
    }

    mutating func end(_ generation: UInt64) -> Bool {
        guard owner == generation else { return false }
        owner = nil
        return true
    }

    func state(at now: Double) -> AgentPointerAppearance.State? {
        guard owner != nil else { return nil }
        if moved { return .dragging }
        return now - downAt >= AgentPointerAssets.feedbackHold ? .holding : .pressed
    }
}

/// Display time only. No input timing, application state or desktop policy.
struct AgentPointerVisualState {
    private(set) var active = false
    private(set) var expired = false
    private var idleSince: Double?

    mutating func begin() {
        active = true
        expired = false
        idleSince = nil
    }
    mutating func finish(at time: Double) {
        active = false
        idleSince = time
    }
    mutating func observeNewWindow(at time: Double) {
        guard !expired, idleSince == nil else { return }
        idleSince = time
    }

    /// Observation and geometry updates must not extend the last operation's lifetime.
    mutating func expireIfIdle(at time: Double) -> Bool {
        guard !active, !expired, let idleSince, time - idleSince >= 30 else { return false }
        expired = true
        return true
    }

    func opacity(at time: Double) -> Float {
        guard !active, let idleSince, time - idleSince >= AgentPointerAssets.idleDelay else { return 1 }
        return Float(AgentPointerAssets.idleOpacity)
    }
}
