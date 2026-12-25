// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

/// The connection owns one bounded mouse pair, with an immutable input scope. Ordinary
/// operations borrow it for a continuation; observations neither consume nor
/// release it. Input enters through the shared global or directed native units.
@MainActor final class NativeDragSession {
    struct Scope: Equatable, Sendable {
        let session: String?
        let instance: String?
        let rootWindow: String?
        let surface: String?

        static let global = Scope(session: nil, instance: nil, rootWindow: nil, surface: nil)
        var isGlobal: Bool { instance == nil }

        @MainActor func waitForTracking(
            waitPrecisely: @MainActor (Int) async throws -> Void = { try await NativeDirectedInputDelay.wait($0) }
        ) async throws {
            if isGlobal { try await Task.sleep(for: .milliseconds(12)) }
            else { try await waitPrecisely(12) }
        }

        var target: [String: Any]? {
            guard !isGlobal else { return nil }
            return ["session": session!, "instance": instance!, "rootWindow": rootWindow!, "surface": surface!,
                    "node": NSNull(), "capture": NSNull()]
        }

        init(session: String?, instance: String?, rootWindow: String?, surface: String?) {
            self.session = session; self.instance = instance; self.rootWindow = rootWindow; self.surface = surface
        }

        init(globalInput: Bool, target: [String: Any]?) throws {
            if globalInput { self = .global; return }
            guard let target else { throw DriverError("application drag requires its window scope", code: .invalidRequest) }
            session = try string(target["session"], label: "session")
            instance = try string(target["instance"], label: "instance")
            rootWindow = try string(target["rootWindow"], label: "rootWindow")
            surface = try string(target["surface"], label: "surface")
        }
    }

    struct Request {
        let id: String
        let point: CGPoint?
        let timeoutMs: Int?

        init(kind: String, parameters: [String: Any], permitsElement: Bool = false) throws {
            let hasPoint = parameters["x"] != nil || parameters["y"] != nil
            let pointKeys: Set<String> = permitsElement && !hasPoint ? [] : ["x", "y"]
            let keys: Set<String> = kind == "drag_begin" ? pointKeys.union(["gestureId", "timeoutMs"])
                : kind == "drag_move" ? pointKeys.union(["gestureId"]) : ["gestureId"]
            let value = try object(parameters, keys: keys)
            id = try string(value["gestureId"], label: "gestureId")
            guard UUID(uuidString: id) != nil else {
                throw DriverError("gestureId must be a UUID", code: .invalidRequest)
            }
            if kind == "drag_end" || permitsElement && !hasPoint { point = nil } else {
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
        let scope: Scope
        var deadline: TimeInterval?
        let timeout: TimeInterval
        let source: CGEventSource
        let group = Int64.random(in: 1...Int64(Int16.max))
        let releaseDesktop: () -> Void
        var finishPreparation: (@MainActor () async -> Bool)?
        var checkFileDrag: ((CGPoint) throws -> Void)?
        let post: (CGEvent) -> Void
        let activity = NativePointerActivity.current
        let validateOwner: () throws -> Void
        let makeEvent: ((CGEventType, CGPoint, CGEventSource) throws -> CGEvent)?
        let windowID: UInt32?
        let releaseEvent: ((CGEvent, () -> Void) -> Bool)?
        var point: CGPoint
        var origin: CGPoint
        var closing = false
        let pair: NativeDragPair

        init(request: Request, scope: Scope, source: CGEventSource, releaseDesktop: @escaping () -> Void,
             post: @escaping (CGEvent) -> Void, postRelease: @escaping @Sendable (CGEvent) -> Void,
             validateOwner: @escaping () throws -> Void,
             makeEvent: ((CGEventType, CGPoint, CGEventSource) throws -> CGEvent)?, windowID: UInt32?,
             releaseEvent: ((CGEvent, () -> Void) -> Bool)?, deadlineRelease: (@Sendable (CGEvent) -> Bool)?) {
            id = request.id
            self.scope = scope
            point = request.point!
            origin = request.point!
            self.source = source
            timeout = Double(request.timeoutMs!) / 1000
            self.releaseDesktop = releaseDesktop
            self.post = post
            self.validateOwner = validateOwner
            self.makeEvent = makeEvent
            self.windowID = windowID
            self.releaseEvent = releaseEvent
            pair = deadlineRelease.map { NativeDragPair(dispatchedRelease: $0) } ?? NativeDragPair(postRelease: postRelease)
        }

        func event(_ type: CGEventType, at point: CGPoint) throws -> CGEvent {
            if let makeEvent { return try makeEvent(type, point, source) }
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
    private var lastEnded: (id: String, scope: Scope, pair: NativeDragPair, cleanupConfirmed: Bool)?
    private var lastEndedID: String? { lastEnded?.id }
    private var ending: Task<Void, Never>?
    private let now: () -> TimeInterval

    init(now: @escaping () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }) { self.now = now }

    func cleanupUnconfirmed(for id: String) -> Bool {
        guard let lastEnded, lastEnded.id == id else { return false }
        return !lastEnded.cleanupConfirmed
    }

    /// No operation, permission check, expiry transition or input is performed.
    /// A previous completed gesture remains queryable until another one ends.
    func state(_ raw: Any?) throws -> [String: Any] {
        let fields = try object(raw, keys: ["gestureId"])
        let id = try Request(kind: "drag_end", parameters: fields).id
        let pair = held?.id == id ? held?.pair : lastEnded?.id == id ? lastEnded?.pair : nil
        let sample = pair?.snapshot()
        let scope = held?.id == id ? held?.scope : lastEnded?.id == id ? lastEnded?.scope : nil
        let position: Any = sample?.position.map { ["x": Double($0.x), "y": Double($0.y)] } as Any? ?? NSNull()
        return [
            "gestureId": id, "state": sample?.state ?? "unknown",
            "remainingMs": sample?.remainingMs as Any? ?? NSNull(),
            "timeoutMs": sample?.timeoutMs as Any? ?? NSNull(),
            "endReason": sample?.endReason?.rawValue as Any? ?? NSNull(),
            "position": position,
            "sampledAtUptimeMs": sample?.sampledAtUptimeMs
                ?? Double(DispatchTime.now().uptimeNanoseconds) / 1_000_000,
            "scope": scope.map { $0.isGlobal ? "global" : "app" } as Any? ?? NSNull(),
            "releaseDispatch": sample?.releaseDispatch as Any? ?? NSNull(),
        ]
    }

    /// Returns whether this write borrows an existing desktop lease. Rejecting
    /// competing writes prevents a click/key from corrupting the held pair.
    func admit(kind: String, parameters: [String: Any], globalInput: Bool, writable: Bool,
               target: [String: Any]? = nil) throws -> Bool {
        expire()
        guard writable else { return false }
        let staged = ["drag_begin", "drag_move", "drag_end"].contains(kind)
        var fields = parameters
        let bound = globalInput && kind == "drag_begin" && fields.removeValue(forKey: "windowPoint") != nil
        let request = staged ? try Request(kind: kind, parameters: fields, permitsElement: !globalInput || bound) : nil
        let scope = staged ? try Scope(globalInput: globalInput, target: target) : nil
        if let held {
            guard let request, request.id == held.id, scope == held.scope,
                  kind == "drag_end" || kind == "drag_move" && !held.closing else {
                throw DriverError("a held drag owns the desktop; release it before another write", code: .invalidRequest)
            }
            return true
        }
        if kind == "drag_end", request?.id == lastEndedID, scope == lastEnded?.scope { return true }
        if kind == "drag_move" || kind == "drag_end" || kind == "drag_begin" && request?.id == lastEndedID {
            throw DriverError("drag gesture has ended or is unknown; no input sent", code: .staleTarget)
        }
        return false
    }

    func begin(parameters: [String: Any], source: CGEventSource, takeDesktop: () throws -> (() -> Void),
               check: () throws -> Void, onDispatch: () throws -> Void,
               post: @escaping (CGEvent) -> Void, postRelease: @escaping @Sendable (CGEvent) -> Void,
               onPosted: () -> Void,
               scope: Scope = .global, validateOwner: @escaping () throws -> Void = {},
               makeEvent: ((CGEventType, CGPoint, CGEventSource) throws -> CGEvent)? = nil,
               windowID: UInt32? = nil, releaseEvent: ((CGEvent, () -> Void) -> Bool)? = nil,
               deadlineRelease: (@Sendable (CGEvent) -> Bool)? = nil,
               prepareDirectedHover: (() throws -> Void) throws -> Void = { try $0() },
               resolvePress: (() throws -> CGPoint)? = nil,
               checkFileDrag: ((CGPoint) throws -> Void)? = nil,
               finishPreparation: (@MainActor () async -> Bool)? = nil) async throws {
        _ = try admit(kind: "drag_begin", parameters: parameters, globalInput: scope.isGlobal, writable: true,
                      target: scope.target)
        let request = try Request(kind: "drag_begin", parameters: parameters)
        // Construct the complete press/release pair before transferring the
        // lease or posting any input. Allocation failure has no desktop effect.
        var releaseDesktop: (() -> Void)?
        let value = Held(request: request, scope: scope, source: source, releaseDesktop: { releaseDesktop?() },
                         post: post, postRelease: postRelease,
                         validateOwner: validateOwner, makeEvent: makeEvent, windowID: windowID,
                         releaseEvent: releaseEvent, deadlineRelease: deadlineRelease)
        let move = try value.event(.mouseMoved, at: value.point)
        let down = try value.event(.leftMouseDown, at: value.point)
        let up = try value.event(.leftMouseUp, at: value.point)
        let tracking = try value.event(.leftMouseDragged, at: value.point)
        try check()
        releaseDesktop = try takeDesktop()
        value.finishPreparation = finishPreparation
        value.checkFileDrag = checkFileDrag
        held = value
        do {
            if scope.isGlobal {
                // The explicit desktop move is already part of the requested input.
                try onDispatch()
                try value.pair.send(move, post: post)
                onPosted()
            } else {
                // A directed hover can invalidate the target before a press.
                try prepareDirectedHover { try value.pair.send(move, post: post) }
            }
            try await Task.sleep(for: .milliseconds(15))
            try checkHeld(value, check: check)
            // AppKit may reposition the same addressed window in response to
            // the hover. Rebase the original packet group before its sole
            // down. Once held, tracking and release follow screen motion.
            if !scope.isGlobal, let updated = try resolvePress?() {
                value.point = updated
                value.origin = updated
                down.location = updated
                up.location = updated
                tracking.location = updated
            }
            try value.checkFileDrag?(value.point)
            if !scope.isGlobal { try onDispatch() }
            value.deadline = now() + value.timeout
            try value.pair.press(down, release: up, timeout: value.timeout, post: post) { [weak self, weak value] in
                Task { @MainActor in
                    guard let self, let value, self.held === value else { return }
                    self.stop(reason: .expired)
                }
            }
            onPosted()
            value.activity?.heldEvent(.leftMouseDown, at: value.point)
            try await scope.waitForTracking()
            try checkHeld(value, check: check)
            try value.checkFileDrag?(value.point)
            try value.pair.send(tracking, post: post)
            onPosted()
        } catch {
            await finish(value, reason: Task.isCancelled ? .cancelled : .operationFailed)
            throw error
        }
    }

    func move(parameters: [String: Any], check: () throws -> Void,
              onDispatch: () throws -> Void, onPosted: () -> Void, scope: Scope = .global,
              windowID: UInt32? = nil) async throws {
        _ = try admit(kind: "drag_move", parameters: parameters, globalInput: scope.isGlobal, writable: true,
                      target: scope.target)
        let request = try Request(kind: "drag_move", parameters: parameters)
        guard let value = held, value.id == request.id else {
            throw DriverError("drag gesture has ended", code: .staleTarget)
        }
        do {
            guard value.windowID == windowID else {
                throw DriverError("drag continuation belongs to a different native window", code: .staleTarget)
            }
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
            for (index, (event, point)) in events.enumerated() {
                try await scope.waitForTracking()
                try checkHeld(value, check: check)
                // A wait can end in cancellation or a changed receiver before
                // any motion. An owned cleanup release is not a move.
                try value.checkFileDrag?(point)
                if index == 0 { try onDispatch() }
                try value.pair.send(event, post: value.post)
                value.point = point
                onPosted()
                value.activity?.heldEvent(.leftMouseDragged, at: point)
            }
        } catch {
            await finish(value, reason: Task.isCancelled ? .cancelled : .operationFailed)
            throw error
        }
    }

    /// Returns false for an already released id. It cannot release a different
    /// gesture, even if a delayed continuation arrives after a new begin.
    func end(parameters: [String: Any], onDispatch: () throws -> Void, onPosted: () -> Void,
             scope: Scope = .global, onRelease: (() -> Void)? = nil) async throws -> Bool {
        _ = try admit(kind: "drag_end", parameters: parameters, globalInput: scope.isGlobal, writable: true,
                      target: scope.target)
        let request = try Request(kind: "drag_end", parameters: parameters)
        guard let value = held, value.id == request.id, !value.closing else {
            await ending?.value
            return false
        }
        do { try onDispatch() } catch {
            await finish(value, reason: Task.isCancelled ? .cancelled : .operationFailed)
            throw error
        }
        let released = await finish(value, reason: .explicitRelease, onRelease: onRelease)
        // The independent timer may win while a synchronous preflight is
        // running. Its terminal snapshot is not evidence of this call's input.
        if released, value.pair.snapshot().releaseDispatch == "dispatched" { onPosted() }
        return released
    }

    private func checkHeld(_ value: Held, check: () throws -> Void) throws {
        expire()
        guard held === value, !value.closing, !value.pair.isClosed else {
            throw DriverError("drag gesture expired or was released", code: .staleTarget)
        }
        try check()
        try value.validateOwner()
    }

    private func expire() {
        if let held, held.pair.isClosed || held.deadline.map({ now() >= $0 }) == true { stop(reason: .expired) }
    }

    /// Per-request failure closes the held pair, except when capture alone was
    /// revoked: explicit global input retains its independent permission.
    func operationClosed(success: Bool, reason: String?) {
        if !success, reason != "sharing_stopped" || held?.scope.isGlobal == false {
            stop(reason: reason == "cancelled" ? .cancelled : .operationFailed)
        }
    }

    /// Post the owned up synchronously, even if the caller is being cancelled.
    /// Keep the lease through the existing cancellation-safe delivery settling.
    @discardableResult func stop(reason: NativeDragPair.EndReason = .cancelled, onRelease: (() -> Void)? = nil) -> Bool {
        guard let value = held, !value.closing else { return false }
        value.closing = true
        let released: Bool
        if let releaseEvent = value.releaseEvent {
            released = value.pair.release(dispatchedPost: { event in releaseEvent(event, { onRelease?() }) }, reason: reason)
        } else {
            released = value.pair.release(post: { event in onRelease?(); value.post(event) }, reason: reason)
        }
        ending = Task { @MainActor [weak self] in
            await value.pair.settle(directed: !value.scope.isGlobal)
            let confirmed = await value.finishPreparation?() ?? true
            value.releaseDesktop()
            guard let self, self.held === value else { return }
            self.lastEnded = (value.id, value.scope, value.pair, confirmed)
            self.held = nil
            self.ending = nil
            value.activity?.ended(at: value.point, dispatch: value.pair.snapshot().releaseDispatch)
        }
        return released
    }

    @discardableResult func finish(reason: NativeDragPair.EndReason = .explicitRelease,
                                  onRelease: (() -> Void)? = nil) async -> Bool {
        let released = stop(reason: reason, onRelease: onRelease)
        await ending?.value
        return released
    }

    @discardableResult private func finish(_ value: Held, reason: NativeDragPair.EndReason,
                                          onRelease: (() -> Void)? = nil) async -> Bool {
        guard held === value else { return false }
        return await finish(reason: reason, onRelease: onRelease)
    }
}
