// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

struct NativeChromiumPointDisputed: NativeClickMechanismFailure, CustomStringConvertible {
    let code = FailureCode.inputUnavailable
    let description = "competing Chromium hit replies could not confirm the selected pointer point"

    func recovery(in _: NativeClickRecoveryContext) -> NativeClickRecovery { .routeUnavailable }
}

/// Chromium's synchronous AX hit starts a renderer query but can return the
/// previous result whenever its rectangle contains the queried point. A
/// cross-point round trip can establish that the renderer updated its hit.
@MainActor struct NativeChromiumHitRefresh<Node> {
    static var pointQueryTimeout: TimeInterval { 0.025 }
    enum Outcome: String {
        case rendererHitChanged, samePointRefresh, intervalElapsed

        func checkSecondPress(requiresRendererReply: Bool) throws {
            if self == .intervalElapsed {
                throw DriverError("the system double-click interval elapsed after the first click", code: .inputUnavailable)
            }
            if self == .samePointRefresh && requiresRendererReply {
                throw DriverError("the first click was sent; Chromium did not confirm the button under the second press",
                                  code: .inputUnavailable)
            }
        }
    }
    enum CenterReplySource: String { case markedCenter, movedCaption, repeatedCrossPoint }
    private struct SecondDownExpired: Error {}
    struct Calibration {
        let near: CGPoint
        let nearHit: Node
        let centerHit: Node
    }
    let point: CGPoint
    let frame: CGRect
    let window: CGRect
    let same: (Node, Node) -> Bool
    let hit: (CGPoint) throws -> Node?
    let bounds: (Node) throws -> CGRect?
    var now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
    var pause: (Int) async throws -> Void = { try await Task.sleep(for: .milliseconds($0)) }

    private var probes: [CGPoint] {
        // A full-window button can span its own caption. All these points are
        // AX queries only. Both pairs of mouse events keep their original point.
        [CGPoint(x: frame.maxX + 2, y: point.y), CGPoint(x: frame.minX - 2, y: point.y),
         CGPoint(x: point.x, y: frame.maxY + 2), CGPoint(x: point.x, y: frame.minY - 2),
         CGPoint(x: (frame.maxX + point.x) / 2, y: point.y), CGPoint(x: point.x, y: (frame.maxY + point.y) / 2)]
            .filter { $0 != point && window.contains($0) }
    }

    /// The initial hit must appear at the destination, followed by a different
    /// result while querying only the destination.
    private func transition(
        from near: CGPoint, to destination: CGPoint, until deadline: TimeInterval, burstMovedDestination: Bool = false
    ) async throws -> (nearHit: Node, destinationHit: Node)? {
        _ = try hit(near)
        try await pause(7)
        guard now() < deadline, let neighbour = try hit(near), try bounds(neighbour)?.contains(destination) == true,
            let current = try hit(destination), same(current, neighbour) else { return nil }
        let until = min(deadline, now() + 0.021)
        if burstMovedDestination {
            // Another AX client can replace the moved caption's reply between
            // ordinary samples. Spread short bursts across the same interval.
            for readIndex in 0..<48 {
                guard now() < until else { break }
                if readIndex > 0, readIndex.isMultiple(of: 6) {
                    try await pause(2)
                } else {
                    await Task.yield()
                }
                guard now() < until else { break }
                if let current = try hit(destination), !same(current, neighbour) {
                    guard now() < until else { break }
                    return (neighbour, current)
                }
            }
            return nil
        }
        repeat {
            try await pause(4)
            if let current = try hit(destination), !same(current, neighbour) { return (neighbour, current) }
        } while now() < until
        return nil
    }

    private func scan(_ points: [CGPoint], until: TimeInterval) async throws -> Calibration? {
        for near in points {
            guard now() < until else { break }
            if let result = try await transition(from: near, to: point, until: until) {
                return .init(near: near, nearHit: result.nearHit, centerHit: result.destinationHit)
            }
        }
        return nil
    }

    func calibrate() async throws -> Calibration? {
        // An interior point can distinguish the button from its caption. An
        // outside hit may only identify the whole document, including cached
        // geometry returned while a slow first-click handler is still running.
        let deadline = now() + 0.080
        let points = probes
        let inside = points.filter { frame.contains($0) }
        if let result = try await scan(inside, until: min(deadline, now() + 0.040)) { return result }
        if let result = try await scan(points, until: deadline) { return result }
        _ = try hit(point)
        return nil
    }

    /// Only used after the ordinary geometry sample rejected an overlapping
    /// Chromium hit. Require an actual response before resampling the target.
    func confirmInitialHit(until limit: TimeInterval = .infinity) async throws -> Node? {
        guard !probes.isEmpty else { return nil }
        let deadline = min(limit, now() + 0.150)
        repeat {
            if let result = try await scan(probes, until: deadline) { return result.centerHit }
        } while now() < deadline
        return nil
    }

    /// The renderer can initially return the enclosing control, even when a
    /// retained drag handle owns its center. Refresh that exact point only.
    /// A settled answer permits a fresh sample, never geometry-only delivery.
    static func refreshRejectedDrag(
        _ initial: NativeElementHitSelection.Selection<Node>, target: Node, until deadline: TimeInterval,
        same: (Node, Node) -> Bool, now: () -> TimeInterval, qualifies: () throws -> Bool,
        read: (CGPoint) throws -> Node?,
        confirm: (NativeElementHitSelection.Candidate) throws -> NativeElementHitSelection.Observation<Node>
    ) rethrows -> NativeElementHitSelection.Selection<Node> {
        guard initial.basis == .rejected, initial.candidate.source == .center,
            initial.observation.evidence.relation == .otherControl,
            let stale = initial.observation.hit, now() < deadline, try qualifies(),
            let current = try firstPressHit(
                initial: stale, until: deadline, same: same, now: now, read: { try read(initial.candidate.point) }),
            same(current, target), now() < deadline
        else { return initial }
        let fresh = try confirm(initial.candidate)
        guard now() < deadline, fresh.evidence.relation == .target, let original = fresh.hit,
              same(original, target) else { return initial }
        return .init(candidate: initial.candidate, observation: fresh, basis: .exactHit)
    }

    /// Obtain a point-specific sample before selecting a button press. Conflicting
    /// replies that never settle disqualify this point only. A slow provider with
    /// no contradictory evidence keeps the ordinary synchronous result.
    static func firstPressHit(
        initial: Node, retryDisputed: Bool = false, until deadline: TimeInterval, same: (Node, Node) -> Bool,
        now: () -> TimeInterval, read: () throws -> Node?
    ) rethrows -> Node? {
        if let first = try settledPointHit(initial: initial, marker: nil, until: deadline, same: same, now: now, read: read) {
            return first
        }
        // Selection can try other points. Once positioned, spend a bounded
        // part of the same budget resolving this exact point before giving up.
        if retryDisputed {
            for _ in 0..<3 where now() < deadline {
                if let reply = try settledPointHit(initial: nil, marker: nil, until: deadline, same: same, now: now, read: read) {
                    return reply
                }
            }
        }
        return nil
    }

    private static func settledPointHit(
        initial: Node?, marker: Node?, until deadline: TimeInterval, same: (Node, Node) -> Bool,
        now: () -> TimeInterval, read: () throws -> Node?
    ) rethrows -> Node? {
        var sawMarker = marker == nil, unchanged = true
        var reply = initial, consecutive = initial == nil ? 0 : 1
        var first = now()
        let until = min(deadline, first + 0.012)
        for _ in 0..<48 {
            guard now() < until else { break }
            let current = try read()
            if let initial, let current, !same(initial, current) { unchanged = false }
            if let current, let marker, same(current, marker) {
                sawMarker = true
                reply = nil
            } else if sawMarker, let current {
                if let previous = reply, same(previous, current) {
                    consecutive += 1
                    let sampled = now()
                    if consecutive >= 6, sampled - first >= 0.0015, sampled < until { return current }
                } else {
                    reply = current
                    first = now()
                    consecutive = 1
                }
            } else { reply = nil }
        }
        return unchanged ? initial : nil
    }

    /// Other AX clients share this cache. At the frozen point a neighbour's
    /// reply can briefly replace the center reply, even when their bounds overlap.
    /// Bracket a short center-only sample with a separately identifiable marker.
    private func markedCenterReply(_ calibration: Calibration, until deadline: TimeInterval) throws -> Node? {
        // Keep querying the neighbour until its reply reaches the browser.
        // Switching points immediately can coalesce the pending hover updates.
        let markerDeadline = min(deadline, now() + 0.006)
        for _ in 0..<32 {
            guard now() < markerDeadline else { break }
            if let current = try hit(calibration.near), same(current, calibration.nearHit) { break }
        }
        return try Self.settledPointHit(initial: nil, marker: calibration.nearHit, until: deadline,
                                        same: same, now: now, read: { try hit(point) })
    }

    /// A retained caption may move away from the click while the same button
    /// stays under it. At the caption's new point, witness the cached business
    /// hit followed by the caption itself. Return to the frozen business point
    /// and require that same enclosing hit before resuming target validation.
    private func refreshThroughMovedHit(_ calibration: Calibration, until deadline: TimeInterval) async throws
        -> (hit: Node, changedAtCenter: Bool)? {
        guard let rect = try bounds(calibration.centerHit), !rect.contains(point) else { return nil }
        let near = CGPoint(x: rect.midX, y: rect.midY)
        guard frame.contains(near), window.contains(near),
            let observed = try await transition(from: point, to: near, until: deadline, burstMovedDestination: true),
            same(observed.destinationHit, calibration.centerHit),
            try bounds(observed.nearHit)?.contains(point) == true, now() < deadline else { return nil }
        let firstCenter = try hit(point)
        let until = min(deadline, now() + 0.028)
        try await pause(7)
        // The displaced caption excludes the center. Chromium can keep returning
        // the same geometry hit there until its precise center reply arrives.
        while now() < until {
            guard let current = try hit(point) else { return nil }
            if same(current, observed.nearHit) {
                return (current, firstCenter.map { !same($0, current) } ?? false)
            }
            guard let firstCenter, same(current, firstCenter) else { return nil }
            try await pause(4)
        }
        return nil
    }

    /// When Chromium has queued a slow first click, its pre-press calibration
    /// may have found a different marker from the one available after release.
    /// Require two independently marked replies for the same frozen point.
    func bufferedCenterHit(preferred: Calibration, deadline: TimeInterval) async throws -> Node? {
        let until = deadline - Self.finalCheckReserve
        let others = probes.filter { $0 != preferred.near }
        let candidates = [preferred.near] + others.filter(frame.contains) + others.filter { !frame.contains($0) }
        while now() < until {
            for near in candidates {
                guard now() < until else { return nil }
                guard let first = try await transition(from: near, to: point, until: until),
                      let marker = try bounds(first.nearHit), marker.contains(near), marker.contains(point),
                      let center = try bounds(first.destinationHit), center.contains(point), !center.contains(near),
                      now() < until,
                      let second = try await transition(from: near, to: point, until: until),
                      same(first.nearHit, second.nearHit), same(first.destinationHit, second.destinationHit),
                      now() < until else { continue }
                return second.destinationHit
            }
        }
        return nil
    }

    private static var finalCheckReserve: TimeInterval { 0.075 }
    private static var samePointProbePauseMilliseconds: Int { 8 }

    private func confirmsCompetingButton(
        _ first: (nearHit: Node, destinationHit: Node), from near: CGPoint, until deadline: TimeInterval
    ) async throws -> Bool {
        func read(_ location: CGPoint) throws -> Node? {
            guard now() + Self.pointQueryTimeout < deadline else { return nil }
            let reply = try hit(location)
            return now() < deadline ? reply : nil
        }
        guard try read(near) != nil else { return false }
        try await pause(7)
        guard let marker = try read(point), same(marker, first.nearHit) else { return false }
        try await pause(4)
        guard let confirmed = try read(point) else { return false }
        return same(confirmed, first.destinationHit)
    }

    static func uncalibratedValidationLeadTime(firstPressCheckDuration: TimeInterval?) -> TimeInterval {
        let legacyLeadTime = finalCheckReserve - Double(samePointProbePauseMilliseconds) / 1_000
        guard let firstPressCheckDuration, firstPressCheckDuration.isFinite, firstPressCheckDuration > 0
        else { return legacyLeadTime }
        // Leave time for normal validation and dispatch after the optional
        // probes have already returned, with margin over the observed cost.
        return min(legacyLeadTime, max(0.040, 2 * firstPressCheckDuration + 0.016))
    }

    func refresh(
        isCompetingButton: (Node, TimeInterval) throws -> Bool = { _, _ in false },
        preferred: Calibration?, deadline: TimeInterval, firstPressCheckDuration: TimeInterval? = nil,
        resolvedHit: (Node, CenterReplySource) throws -> Void = { _, _ in }
    ) async throws -> Outcome {
        // A suspended poll can resume after the system interval. A synchronous AX read
        // can also finish late. Neither can supply a receiver for this second press.
        func read<Value>(_ query: () throws -> Value) throws -> Value {
            guard now() <= deadline else { throw SecondDownExpired() }
            let result = try query()
            guard now() <= deadline else { throw SecondDownExpired() }
            return result
        }
        let bounded = Self(point: point, frame: frame, window: window, same: same,
            hit: { at in try read { try hit(at) } }, bounds: { node in try read { try bounds(node) } },
            now: now, pause: pause)
        do {
            return try await bounded.pollReleasedHit(preferred: preferred, deadline: deadline,
                firstPressCheckDuration: firstPressCheckDuration, isCompetingButton: isCompetingButton,
                resolvedHit: resolvedHit)
        } catch is SecondDownExpired { return .intervalElapsed }
    }

    private func pollReleasedHit(
        preferred: Calibration?, deadline: TimeInterval, firstPressCheckDuration: TimeInterval?,
        isCompetingButton: (Node, TimeInterval) throws -> Bool,
        resolvedHit: (Node, CenterReplySource) throws -> Void
    ) async throws -> Outcome {
        // First-up can create a new interceptor while Chromium still serves the old AX tree.
        // With no calibrated marker, leave time for the final hit and endpoint validation.
        let reserve = preferred == nil ? min(Self.finalCheckReserve, max(0, deadline - now()) / 3) : 0
        let until = deadline - reserve
        let candidates = probes.filter { $0 != preferred?.near }
        var retryDelayMs = 8
        var previousReply: Node?
        repeat {
            if let preferred, now() < until {
                if frame.contains(preferred.near), let marker = try bounds(preferred.nearHit), frame.contains(marker),
                    marker.contains(point), marker.contains(preferred.near), let center = try bounds(preferred.centerHit),
                    center.contains(point), !center.contains(preferred.near)
                {
                    if let reply = try markedCenterReply(preferred, until: until) {
                        if let previousReply, same(previousReply, reply) {
                            try resolvedHit(reply, .markedCenter)
                            return .rendererHitChanged
                        }
                        previousReply = reply
                        retryDelayMs = 8
                        await Task.yield()
                        continue
                    }
                    // An inconclusive round supplies no new receiver. A different
                    // confirmed reply replaces the previous one before it can qualify.
                    // A blocked renderer cannot return a new marker. Give it time
                    // without continuously polling away the original click interval.
                    let remainingMs = max(0, Int(ceil((until - now()) * 1000)))
                    if remainingMs > 0 { try await pause(min(retryDelayMs, remainingMs)) }
                    retryDelayMs = min(32, retryDelayMs * 2)
                    continue
                }
                previousReply = nil
                if try await transition(from: preferred.near, to: point, until: until) != nil { return .rendererHitChanged }
                if now() < until, let moved = try await refreshThroughMovedHit(preferred, until: until) {
                    // Preserve an exact center reply only when independently repeating the
                    // moved-caption round confirms the original enclosing hit. A same-point
                    // cache reply still goes through the ordinary final hit check.
                    let confirmationDeadline = deadline - Self.finalCheckReserve
                    if moved.changedAtCenter, same(moved.hit, preferred.nearHit), now() < confirmationDeadline,
                        let confirmed = try await refreshThroughMovedHit(preferred, until: confirmationDeadline),
                        confirmed.changedAtCenter, same(confirmed.hit, moved.hit)
                    {
                        try resolvedHit(confirmed.hit, .movedCaption)
                    }
                    return .rendererHitChanged
                }
            }
            for near in candidates {
                guard now() < until else { break }
                if let first = try await transition(from: near, to: point, until: until) {
                    // A different AX client can reseed the app's cache before
                    // the final validation. Preserve a competing button only
                    // when two queries independently return it at the frozen
                    // point after the same marker outside the button.
                    let confirmationDeadline = min(until, deadline - Self.finalCheckReserve)
                    if !frame.contains(near), now() + Self.pointQueryTimeout + 0.011 < confirmationDeadline,
                        try isCompetingButton(first.destinationHit, confirmationDeadline),
                        try await confirmsCompetingButton(first, from: near, until: confirmationDeadline)
                    {
                        try resolvedHit(first.destinationHit, .repeatedCrossPoint)
                    }
                    return .rendererHitChanged
                }
            }
            // A frame may leave no distinct query point inside the window.
            if preferred == nil && candidates.isEmpty { try await pause(6) }
        } while now() < until
        if now() >= deadline { return .intervalElapsed }
        // Leave the provider querying the frozen point for the final target check.
        _ = try hit(point)
        try await pause(Self.samePointProbePauseMilliseconds)
        _ = try hit(point)
        if preferred == nil {
            // Redistribute only the unspent part of the interval. A slow AX
            // probe leaves less time to settle and cannot start another probe.
            let leadTime = Self.uncalibratedValidationLeadTime(firstPressCheckDuration: firstPressCheckDuration)
            let settlingTime = deadline - leadTime - now()
            if settlingTime >= 0.001 { try await pause(Int(settlingTime * 1_000)) }
        }
        return .samePointRefresh
    }
}
