// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

/// The connection owns one bounded, explicitly global mouse pair. Ordinary
/// operations borrow it for a continuation; observations neither consume nor
/// release it. Input still enters through the existing global input unit.
@MainActor final class NativeDragSession {
    struct Request {
        let id: String
        let point: CGPoint?
        let timeoutMs: Int?

        init(kind: String, parameters: [String: Any]) throws {
            let keys: Set<String> = kind == "drag_begin" ? ["gestureId", "x", "y", "timeoutMs"]
                : kind == "drag_move" ? ["gestureId", "x", "y"] : ["gestureId"]
            let value = try object(parameters, keys: keys)
            id = try string(value["gestureId"], label: "gestureId")
            guard UUID(uuidString: id) != nil else {
                throw DriverError("gestureId must be a UUID", code: .invalidRequest)
            }
            if kind == "drag_end" { point = nil } else {
                point = try CGPoint(x: number(value["x"], label: "x"), y: number(value["y"], label: "y"))
            }
            if kind == "drag_begin" {
                let value = try number(value["timeoutMs"], label: "timeoutMs")
                guard value.rounded() == value, (1_000...60_000).contains(value) else {
                    throw DriverError("drag timeoutMs must be an integer from 1000 to 60000", code: .invalidRequest)
                }
                timeoutMs = Int(value)
            } else { timeoutMs = nil }
        }
    }

    @MainActor private final class Held {
        let id: String
        let deadline: TimeInterval
        let source: CGEventSource
        let group = Int64.random(in: 1...Int64(Int16.max))
        let releaseDesktop: () -> Void
        let post: (CGEvent) -> Void
        var point: CGPoint
        let origin: CGPoint
        var closing = false
        var timer: Task<Void, Never>?
        lazy var pair = PairedInput<CGEvent>(
            source: source, post: post, canRelease: { true },
            postRelease: { [weak self] event in
                guard let self else { return }
                event.location = self.point
                event.timestamp = DispatchTime.now().uptimeNanoseconds
                self.post(event)
            })

        init(request: Request, source: CGEventSource, deadline: TimeInterval,
             releaseDesktop: @escaping () -> Void, post: @escaping (CGEvent) -> Void) {
            id = request.id
            point = request.point!
            origin = request.point!
            self.source = source
            self.deadline = deadline
            self.releaseDesktop = releaseDesktop
            self.post = post
        }

        func event(_ type: CGEventType, at point: CGPoint) throws -> CGEvent {
            guard let event = CGEvent(mouseEventSource: source, mouseType: type,
                                      mouseCursorPosition: point, mouseButton: .left) else {
                throw DriverError("cannot allocate drag event", code: .inputUnavailable)
            }
            event.flags = []
            event.setIntegerValueField(.mouseEventDeltaX, value: 0)
            event.setIntegerValueField(.mouseEventDeltaY, value: 0)
            event.setIntegerValueField(.mouseEventClickState, value: 1)
            event.setIntegerValueField(.mouseEventNumber, value: group)
            event.setDoubleValueField(.mouseEventPressure, value: type == .leftMouseUp || type == .mouseMoved ? 0 : 1)
            return event
        }
    }

    private var held: Held?
    private var lastEndedID: String?
    private var ending: Task<Void, Never>?
    private let now: () -> TimeInterval

    init(now: @escaping () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }) { self.now = now }

    /// Returns whether this write borrows an existing desktop lease. Rejecting
    /// competing writes prevents a click/key from corrupting the held pair.
    func admit(kind: String, parameters: [String: Any], globalInput: Bool, writable: Bool) throws -> Bool {
        expire()
        guard writable else { return false }
        let staged = ["drag_begin", "drag_move", "drag_end"].contains(kind)
        let request = staged ? try Request(kind: kind, parameters: parameters) : nil
        guard !staged || globalInput else {
            throw DriverError("staged drag requires explicit global input", code: .invalidRequest)
        }
        if let held {
            guard let request, request.id == held.id, kind == "drag_end" || kind == "drag_move" && !held.closing else {
                throw DriverError("a held drag owns the desktop; release it before another write", code: .invalidRequest)
            }
            return true
        }
        if kind == "drag_end", request?.id == lastEndedID { return true }
        if kind == "drag_move" || kind == "drag_end" || kind == "drag_begin" && request?.id == lastEndedID {
            throw DriverError("drag gesture has ended or is unknown; no input sent", code: .staleTarget)
        }
        return false
    }

    func begin(parameters: [String: Any], source: CGEventSource, takeDesktop: () throws -> (() -> Void),
               check: () throws -> Void, onDispatch: () throws -> Void,
               post: @escaping (CGEvent) -> Void, onPosted: () -> Void) async throws {
        _ = try admit(kind: "drag_begin", parameters: parameters, globalInput: true, writable: true)
        let request = try Request(kind: "drag_begin", parameters: parameters)
        // Construct the complete press/release pair before transferring the
        // lease or posting any input. Allocation failure has no desktop effect.
        var releaseDesktop: (() -> Void)?
        let value = Held(request: request, source: source, deadline: now() + Double(request.timeoutMs!) / 1000,
                         releaseDesktop: { releaseDesktop?() }, post: post)
        let move = try value.event(.mouseMoved, at: value.point)
        let down = try value.event(.leftMouseDown, at: value.point)
        let up = try value.event(.leftMouseUp, at: value.point)
        let tracking = try value.event(.leftMouseDragged, at: value.point)
        try check()
        releaseDesktop = try takeDesktop()
        held = value
        let remaining = max(0, value.deadline - now())
        value.timer = Task { @MainActor [weak self, weak value] in
            do { try await Task.sleep(for: .seconds(remaining)) } catch { return }
            guard let self, let value, self.held === value else { return }
            self.stop()
        }
        do {
            try onDispatch()
            post(move)
            onPosted()
            try await Task.sleep(for: .milliseconds(15))
            try checkHeld(value, check: check)
            down.timestamp = DispatchTime.now().uptimeNanoseconds
            try value.pair.press(down, release: up)
            onPosted()
            try await Task.sleep(for: .milliseconds(12))
            try checkHeld(value, check: check)
            tracking.timestamp = DispatchTime.now().uptimeNanoseconds
            post(tracking)
            onPosted()
        } catch {
            await finish(value)
            throw error
        }
    }

    func move(parameters: [String: Any], check: () throws -> Void,
              onDispatch: () throws -> Void, onPosted: () -> Void) async throws {
        _ = try admit(kind: "drag_move", parameters: parameters, globalInput: true, writable: true)
        let request = try Request(kind: "drag_move", parameters: parameters)
        guard let value = held, value.id == request.id else {
            throw DriverError("drag gesture has ended", code: .staleTarget)
        }
        do {
            let from = value.point, to = request.point!
            let distance = hypot(to.x - from.x, to.y - from.y)
            guard distance.isFinite else { throw DriverError("invalid drag distance", code: .invalidRequest) }
            let count = max(1, Int(min(60, ceil(distance / 8))))
            var events = [(CGEvent, CGPoint)](), previous = from
            for step in 1...count {
                let fraction = Double(step) / Double(count)
                let point = CGPoint(x: from.x + (to.x - from.x) * fraction, y: from.y + (to.y - from.y) * fraction)
                let dx = (point.x - value.origin.x).rounded() - (previous.x - value.origin.x).rounded()
                let dy = (point.y - value.origin.y).rounded() - (previous.y - value.origin.y).rounded()
                guard dx.isFinite, dy.isFinite, abs(dx) < Double(Int64.max), abs(dy) < Double(Int64.max) else {
                    throw DriverError("drag delta exceeds native event range", code: .invalidRequest)
                }
                let event = try value.event(.leftMouseDragged, at: point)
                event.setIntegerValueField(.mouseEventDeltaX, value: Int64(dx))
                event.setIntegerValueField(.mouseEventDeltaY, value: Int64(dy))
                events.append((event, point))
                previous = point
            }
            try checkHeld(value, check: check)
            try onDispatch()
            for (event, point) in events {
                try await Task.sleep(for: .milliseconds(12))
                try checkHeld(value, check: check)
                value.point = point
                event.timestamp = DispatchTime.now().uptimeNanoseconds
                value.post(event)
                onPosted()
            }
        } catch {
            await finish(value)
            throw error
        }
    }

    /// Returns false for an already released id. It cannot release a different
    /// gesture, even if a delayed continuation arrives after a new begin.
    func end(parameters: [String: Any], onDispatch: () throws -> Void, onPosted: () -> Void) async throws -> Bool {
        _ = try admit(kind: "drag_end", parameters: parameters, globalInput: true, writable: true)
        let request = try Request(kind: "drag_end", parameters: parameters)
        guard let value = held, value.id == request.id, !value.closing else {
            await ending?.value
            return false
        }
        do { try onDispatch() } catch { await finish(value); throw error }
        await finish(value)
        onPosted()
        return true
    }

    private func checkHeld(_ value: Held, check: () throws -> Void) throws {
        expire()
        guard held === value, !value.closing else {
            throw DriverError("drag gesture expired or was released", code: .staleTarget)
        }
        try check()
    }

    private func expire() { if let held, now() >= held.deadline { stop() } }

    /// Per-request failure closes the held pair, except when capture alone was
    /// revoked: explicit global input retains its independent permission.
    func operationClosed(success: Bool, reason: String?) {
        if !success, reason != "sharing_stopped" { stop() }
    }

    /// Post the owned up synchronously, even if the caller is being cancelled.
    /// Keep the lease through the existing cancellation-safe delivery settling.
    func stop() {
        guard let value = held, !value.closing else { return }
        value.closing = true
        value.timer?.cancel()
        value.timer = nil
        try? value.pair.release() // Global delivery has no receiver liveness gate.
        ending = Task { @MainActor [weak self] in
            await value.pair.finish()
            value.releaseDesktop()
            guard let self, self.held === value else { return }
            self.lastEndedID = value.id
            self.held = nil
            self.ending = nil
        }
    }

    func finish() async {
        stop()
        await ending?.value
    }

    private func finish(_ value: Held) async {
        guard held === value else { return }
        await finish()
    }
}
