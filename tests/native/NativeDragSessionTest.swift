// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

// RequestLifetime's capture error projection is unrelated to this input-only
// harness; no ScreenCaptureKit sharing service is constructed or exercised.
enum WindowSharing {
    static var userStopFailure: DriverError {
        DriverError("test capture revoked", code: .desktopUnavailable, captureAccessUnavailable: true)
    }
}

/// Real CoreGraphics events with a recording transport. Never posts to the
/// user's desktop; exercises the production pair/session and protocol parser.
@main struct NativeDragSessionTest {
    final class EventLog: @unchecked Sendable {
        private let lock = NSLock()
        private var recorded = [(CGEvent, TimeInterval)]()
        var events: [CGEvent] { lock.withLock { recorded.map { $0.0 } } }
        var times: [(CGEventType, TimeInterval)] { lock.withLock { recorded.map { ($0.0.type, $0.1) } } }
        func append(_ event: CGEvent) {
            lock.withLock { recorded.append((event.copy()!, ProcessInfo.processInfo.systemUptime)) }
        }
    }

    @MainActor final class Scene {
        let session: NativeDragSession
        let id = UUID().uuidString
        let source = CGEventSource(stateID: .privateState)!
        let scope: NativeDragSession.Scope
        let windowID: UInt32?
        let log = EventLog()
        var events: [CGEvent] { log.events }
        var leasesTaken = 0
        var leasesReleased = 0
        var leaseReturnTimes = [TimeInterval]()
        var dispatches = 0
        var accepted = 0
        var cancelAfterPosting: CGEventType?

        func recordPost() {
            accepted += 1
            // The pair has accepted the event and released its lock. Trigger
            // cancellation at that boundary, independent of executor latency.
            guard let type = cancelAfterPosting, log.times.last?.0 == type else { return }
            cancelAfterPosting = nil
            withUnsafeCurrentTask { $0?.cancel() }
        }

        init(now: @escaping () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
             scope: NativeDragSession.Scope = .global, windowID: UInt32? = nil) {
            session = NativeDragSession(now: now)
            self.scope = scope
            self.windowID = windowID
        }

        var downs: Int { events.filter { $0.type == .leftMouseDown }.count }
        var ups: Int { events.filter { $0.type == .leftMouseUp }.count }
        func parameters(_ id: String? = nil, x: Double = 10.25, y: Double = 20.5) -> [String: Any] {
            ["gestureId": id ?? self.id, "x": x, "y": y]
        }
        func begin(timeoutMs: Int = 30_000, id: String? = nil) async throws {
            var parameters = parameters(id)
            parameters["timeoutMs"] = timeoutMs
            try await session.begin(
                parameters: parameters, source: source,
                takeDesktop: {
                    self.leasesTaken += 1
                    return {
                        self.leasesReleased += 1
                        self.leaseReturnTimes.append(ProcessInfo.processInfo.systemUptime)
                    }
                },
                check: { try Task.checkCancellation() }, onDispatch: { self.dispatches += 1 },
                post: { self.log.append($0) }, postRelease: { [log] in log.append($0) },
                onPosted: recordPost, scope: scope, windowID: windowID)
        }
        func move(x: Double, y: Double = 20.5) async throws {
            try await session.move(parameters: parameters(x: x, y: y), check: { try Task.checkCancellation() },
                                   onDispatch: { self.dispatches += 1 }, onPosted: recordPost,
                                   scope: scope, windowID: windowID)
        }
        func end(_ id: String? = nil) async throws -> Bool {
            try await session.end(parameters: ["gestureId": id ?? self.id],
                                  onDispatch: { self.dispatches += 1 }, onPosted: recordPost, scope: scope)
        }
        func requireDeliverySettled() {
            let ups = log.times.filter { $0.0 == .leftMouseUp }.map { $0.1 }
            precondition(ups.count == leaseReturnTimes.count)
            for (up, returned) in zip(ups, leaseReturnTimes) {
                precondition(returned - up >= 0.025, "desktop lease returned before mouse-up delivery settled")
            }
        }
    }

    static func require(_ value: Bool) { precondition(value) }

    @MainActor static func expectFailure(_ body: () throws -> Void) {
        do { try body(); preconditionFailure("expected no-effect rejection") } catch {}
    }

    @MainActor static func main() async throws {
        try await failedBeforePressHasNoKnownGesture()
        try await heldObservationAdjustmentAndRelease()
        try await expiredAndStaleHandles()
        try await cancellationAndShutdown()
        try await requestLifetimeAndSharingStop()
        try await completedRequestDeadlineIsIgnored()
        try await absoluteTimer()
        try await blockedMainActorDeadline()
        try await deadlineRacesWithMoveAndRelease()
        try await deadlineWinsDuringReleasePreflight()
        try await endedTimerCannotReleaseNextGesture()
        try await malformedRequests()
        try await authoritativeStateIsReadOnly()
        try await stateRetainsTerminalReasons()
        try await applicationScopeOwnsPair()
        try await applicationReceiverAndSharingChanges()
        try await unavailableApplicationReleaseIsNotDispatched()
        try applicationEventCoordinates()
        try addressedEndpointContracts()
        print("NativeDragSession: held observation, adjustment, release, stale handles, TTL, cancellation and validation passed")
    }

    @MainActor static func applicationEventCoordinates() throws {
        let source = CGEventSource(stateID: .privateState)!
        for point in [CGPoint(x: 148, y: 253), CGPoint(x: -800.25, y: -120.5), CGPoint(x: 0, y: 867)] {
            for type in [CGEventType.mouseMoved, .leftMouseDown, .leftMouseDragged, .leftMouseUp] {
                let event = try NativeAppDragEvents.event(type, at: point, source: source, window: 41)
                precondition(event.location == point,
                             "NSEvent's bottom-origin bridge must not change the planned screen point")
                precondition(event.type == type && event.getIntegerValueField(CGEventField(rawValue: 51)!) == 41)
                precondition(event.getIntegerValueField(.mouseEventSubtype) == 3)
            }
        }
    }

    @MainActor static func applicationScopeOwnsPair() async throws {
        let owner = NativeDragSession.Scope(session: "session", instance: "app", rootWindow: "window", surface: "surface")
        let scene = Scene(scope: owner, windowID: 41)
        try await scene.begin()
        precondition(scene.downs == 1 && scene.ups == 0)
        require(try scene.session.state(["gestureId": scene.id])["scope"] as? String == "app")
        var newerCapture = owner.target!
        newerCapture["capture"] = "new-observation"
        require(try scene.session.admit(kind: "drag_move", parameters: scene.parameters(), globalInput: false,
                                        writable: true, target: newerCapture))
        expectFailure {
            _ = try scene.session.admit(kind: "drag_move", parameters: scene.parameters(), globalInput: true, writable: true)
        }
        for key in ["session", "instance", "rootWindow", "surface"] {
            var other = owner.target!
            other[key] = "other"
            expectFailure {
                _ = try scene.session.admit(kind: "drag_end", parameters: ["gestureId": scene.id],
                                            globalInput: false, writable: true, target: other)
            }
        }
        require(try !scene.session.admit(kind: "read", parameters: [:], globalInput: false, writable: false))
        try await scene.move(x: 95)
        try await scene.move(x: 91)
        precondition(scene.downs == 1 && scene.ups == 0)
        require(try await scene.end())
        precondition(scene.ups == 1 && scene.leasesReleased == 1)
        require(try await !scene.end())
        require(try scene.session.state(["gestureId": scene.id])["scope"] as? String == "app")
        expectFailure {
            _ = try scene.session.admit(kind: "drag_end", parameters: ["gestureId": scene.id],
                                        globalInput: true, writable: true)
        }
        scene.requireDeliverySettled()
    }

    @MainActor static func applicationReceiverAndSharingChanges() async throws {
        let owner = NativeDragSession.Scope(session: "session", instance: "app", rootWindow: "window", surface: "surface")
        let scene = Scene(scope: owner, windowID: 41)
        try await scene.begin()
        do {
            try await scene.session.move(parameters: scene.parameters(x: 30), check: {}, onDispatch: {}, onPosted: {},
                                         scope: owner, windowID: 42)
            preconditionFailure("a new native window cannot inherit an earlier press")
        } catch {}
        precondition(scene.downs == 1 && scene.ups == 1 && scene.leasesReleased == 1)
        precondition(scene.events.filter { $0.type == .leftMouseDragged }.count == 1,
                     "different-window continuation must not send a move")
        let revoked = Scene(scope: owner, windowID: 41)
        try await revoked.begin()
        revoked.session.operationClosed(success: false, reason: "sharing_stopped")
        await revoked.session.finish()
        precondition(revoked.ups == 1 && revoked.leasesReleased == 1,
                     "capture revocation must close an image-bound application drag")
    }

    @MainActor static func unavailableApplicationReleaseIsNotDispatched() async throws {
        let scope = NativeDragSession.Scope(session: "s", instance: "a", rootWindow: "w", surface: "surface")
        for expires in [false, true] {
            let scene = Scene(scope: scope, windowID: 12)
            var parameters = scene.parameters()
            parameters["timeoutMs"] = expires ? 1_000 : 30_000
            try await scene.session.begin(
                parameters: parameters, source: scene.source,
                takeDesktop: { scene.leasesTaken += 1; return { scene.leasesReleased += 1 } },
                check: {}, onDispatch: {}, post: scene.log.append,
                postRelease: { [log = scene.log] in log.append($0) }, onPosted: {},
                scope: scope, windowID: 12, releaseEvent: { _, _ in false }, deadlineRelease: { _ in false })
            let before = scene.events.count
            var accepted = 0
            if expires {
                try await Task.sleep(for: .milliseconds(1100))
                await scene.session.finish()
            } else {
                require(try await scene.session.end(parameters: ["gestureId": scene.id], onDispatch: {},
                                                    onPosted: { accepted += 1 }, scope: scope))
            }
            let state = try scene.session.state(["gestureId": scene.id])
            precondition(state["state"] as? String == (expires ? "expired" : "released"))
            precondition(state["releaseDispatch"] as? String == "notDispatched")
            precondition(scene.events.count == before && scene.ups == 0 && accepted == 0)
            precondition(scene.leasesReleased == 1, "a gone receiver must not leak the gesture lease")
        }
    }

    @MainActor static func heldObservationAdjustmentAndRelease() async throws {
        let scene = Scene()
        try await scene.begin()
        precondition(scene.downs == 1 && scene.ups == 0 && scene.leasesReleased == 0)
        let beforeRead = scene.events.count
        require(try !scene.session.admit(kind: "read", parameters: [:], globalInput: false, writable: false))
        precondition(scene.events.count == beforeRead && scene.leasesReleased == 0)
        expectFailure {
            _ = try scene.session.admit(kind: "click", parameters: [:], globalInput: true, writable: true)
        }
        expectFailure {
            _ = try scene.session.admit(kind: "focus", parameters: [:], globalInput: false, writable: true)
        }
        var secondBegin = scene.parameters(UUID().uuidString)
        secondBegin["timeoutMs"] = 30_000
        expectFailure {
            _ = try scene.session.admit(kind: "drag_begin", parameters: secondBegin, globalInput: true, writable: true)
        }
        precondition(scene.downs == 1 && scene.ups == 0 && scene.leasesReleased == 0,
                     "a rejected second begin must preserve the original held gesture")
        try await scene.move(x: 110.8)
        // A screenshot/read between segments leaves the same native down held.
        _ = try scene.session.admit(kind: "read", parameters: [:], globalInput: false, writable: false)
        try await scene.move(x: 94.1)
        precondition(scene.downs == 1 && scene.ups == 0 && scene.leasesReleased == 0)
        let groups = Set(scene.events.map { $0.getIntegerValueField(.mouseEventNumber) })
        precondition(groups.count == 1)
        let delta = scene.events.reduce(Int64(0)) { $0 + $1.getIntegerValueField(.mouseEventDeltaX) }
        precondition(delta == Int64((94.1 - 10.25).rounded()), "fractional deltas must not accumulate per-segment drift")
        require(try await scene.end())
        precondition(scene.ups == 1 && scene.leasesTaken == 1 && scene.leasesReleased == 1)
        precondition(scene.events.last!.location == CGPoint(x: 94.1, y: 20.5))
        let afterEnd = scene.events.count
        require(try await !scene.end())
        precondition(scene.events.count == afterEnd && scene.leasesReleased == 1)
        scene.requireDeliverySettled()
    }

    @MainActor static func failedBeforePressHasNoKnownGesture() async throws {
        let scene = Scene()
        var parameters = scene.parameters()
        parameters["timeoutMs"] = 30_000
        do {
            try await scene.session.begin(
                parameters: parameters, source: scene.source,
                takeDesktop: { scene.leasesTaken += 1; return { scene.leasesReleased += 1 } },
                check: {}, onDispatch: { throw DriverError("pre-press failure", code: .inputUnavailable) },
                post: scene.log.append, postRelease: { [log = scene.log] in log.append($0) }, onPosted: {})
            preconditionFailure("expected begin to fail before mouse-down")
        } catch {}
        let state = try scene.session.state(["gestureId": scene.id])
        precondition(scene.events.isEmpty && scene.leasesReleased == 1)
        precondition(state["state"] as? String == "unknown", "an unpressed pair is not a released gesture")
        for key in ["remainingMs", "timeoutMs", "position", "endReason"] {
            precondition(state[key] is NSNull, "unknown gesture must have no fabricated \(key)")
        }
    }

    @MainActor static func authoritativeStateIsReadOnly() async throws {
        let scene = Scene()
        func state(_ id: String? = nil) throws -> [String: Any] {
            let result = try scene.session.state(["gestureId": id ?? scene.id])
            precondition(Set(result.keys) == Set([
                "gestureId", "state", "remainingMs", "timeoutMs", "endReason", "position", "sampledAtUptimeMs",
                "scope", "releaseDispatch",
            ]))
            precondition(JSONSerialization.isValidJSONObject(result))
            return result
        }
        let unknown = try state()
        precondition(unknown["state"] as? String == "unknown")
        precondition(unknown["remainingMs"] is NSNull && unknown["position"] is NSNull)
        expectFailure { _ = try scene.session.state(["gestureId": "not-a-uuid"]) }
        expectFailure { _ = try scene.session.state(["gestureId": scene.id, "timeoutMs": 60_000]) }
        precondition(scene.events.isEmpty && scene.leasesTaken == 0)

        try await scene.begin(timeoutMs: 3_000)
        let before = scene.events.count
        let first = try state()
        try await Task.sleep(for: .milliseconds(50))
        let second = try state()
        precondition(first["state"] as? String == "holding" && first["timeoutMs"] as? Int == 3_000)
        precondition(first["endReason"] is NSNull)
        precondition((second["remainingMs"] as! Int) < (first["remainingMs"] as! Int))
        precondition((second["sampledAtUptimeMs"] as! Double) > (first["sampledAtUptimeMs"] as! Double))
        precondition(scene.events.count == before, "state sampling must not dispatch or renew input")
        try await scene.move(x: 31.25, y: 42.5)
        let moved = try state()
        let point = moved["position"] as! [String: Double]
        precondition(point == ["x": 31.25, "y": 42.5])
        require(try await scene.end())
        let ended = try state()
        precondition(ended["state"] as? String == "released" && ended["remainingMs"] as? Int == 0)
        precondition(ended["endReason"] as? String == "explicit_release")

        let next = UUID().uuidString
        try await scene.begin(id: next)
        let beforeOldQuery = scene.events.count
        require(try state()["state"] as? String == "released")
        require(try state(next)["state"] as? String == "holding")
        precondition(scene.events.count == beforeOldQuery && scene.ups == 1)
        require(try await scene.end(next))
        require(try state()["state"] as? String == "unknown")
        require(try state(next)["state"] as? String == "released")

        var admissionTime = 100.0
        let overdueAdmission = Scene(now: { admissionTime })
        try await overdueAdmission.begin(timeoutMs: 1_000)
        admissionTime += 2
        let beforeQuery = overdueAdmission.events.count
        let stillPhysical = try overdueAdmission.session.state(["gestureId": overdueAdmission.id])
        precondition(stillPhysical["state"] as? String == "holding")
        precondition(overdueAdmission.events.count == beforeQuery,
                     "status must not invoke admission expiry or synthesize a release")
        await overdueAdmission.session.finish()
    }

    @MainActor static func stateRetainsTerminalReasons() async throws {
        for reason in [NativeDragPair.EndReason.cancelled, .operationFailed, .connectionClosed] {
            let scene = Scene()
            try await scene.begin()
            scene.session.stop(reason: reason)
            let state = try scene.session.state(["gestureId": scene.id])
            precondition(state["state"] as? String == "released")
            precondition(state["endReason"] as? String == reason.rawValue)
            await scene.session.finish()
            let count = scene.events.count
            require(try scene.session.state(["gestureId": scene.id])["endReason"] as? String == reason.rawValue)
            precondition(scene.events.count == count && scene.ups == 1)
        }
    }

    @MainActor static func expiredAndStaleHandles() async throws {
        var time = 100.0
        let scene = Scene(now: { time })
        try await scene.begin(timeoutMs: 1_000)
        time += 1.1
        // Even a read admission observes expiry without needing a new write.
        _ = try scene.session.admit(kind: "read", parameters: [:], globalInput: false, writable: false)
        precondition(scene.ups == 1)
        await scene.session.finish()
        precondition(scene.leasesReleased == 1)
        require(try await !scene.end())
        expectFailure {
            _ = try scene.session.admit(kind: "drag_move", parameters: scene.parameters(), globalInput: true, writable: true)
        }
        let next = UUID().uuidString
        try await scene.begin(id: next)
        let before = scene.events.count
        do { _ = try await scene.end(); preconditionFailure("old handle released the next gesture") } catch {}
        precondition(scene.events.count == before && scene.ups == 1 && scene.leasesReleased == 1)
        require(try await scene.end(next))
        precondition(scene.ups == 2 && scene.leasesReleased == 2)
    }

    @MainActor static func cancellationAndShutdown() async throws {
        let beforePress = Scene()
        beforePress.cancelAfterPosting = .mouseMoved
        let hover = Task { @MainActor in try await beforePress.begin() }
        do { try await hover.value; preconditionFailure("cancelled hover succeeded") } catch is CancellationError {}
        precondition(beforePress.events.map(\.type) == [.mouseMoved] && beforePress.leasesReleased == 1)

        let beginScene = Scene()
        beginScene.cancelAfterPosting = .leftMouseDown
        let begin = Task { @MainActor in try await beginScene.begin() }
        do { try await begin.value; preconditionFailure("cancelled begin succeeded") } catch is CancellationError {}
        precondition(beginScene.events.map(\.type) == [.mouseMoved, .leftMouseDown, .leftMouseUp])
        precondition(beginScene.downs == 1 && beginScene.ups == 1 && beginScene.leasesReleased == 1)
        beginScene.requireDeliverySettled()

        let app = NativeDragSession.Scope(session: "session", instance: "app", rootWindow: "window", surface: "surface")
        for moveScene in [Scene(), Scene(scope: app, windowID: 41)] {
            try await moveScene.begin()
            // The initial tracking event has already been sent. Cancel after
            // the first actual displacement in the continuation.
            moveScene.cancelAfterPosting = .leftMouseDragged
            let move = Task { @MainActor in try await moveScene.move(x: 1000) }
            do { try await move.value; preconditionFailure("cancelled move succeeded") } catch is CancellationError {}
            precondition(moveScene.events.map(\.type) == [
                .mouseMoved, .leftMouseDown, .leftMouseDragged, .leftMouseDragged, .leftMouseUp,
            ])
            precondition(moveScene.downs == 1 && moveScene.ups == 1 && moveScene.leasesReleased == 1)
            let lastDrag = moveScene.events.last { $0.type == .leftMouseDragged }!
            precondition(moveScene.events.last!.location == lastDrag.location)
            moveScene.requireDeliverySettled()
        }

        let shutdownScene = Scene()
        try await shutdownScene.begin()
        shutdownScene.session.stop()
        precondition(shutdownScene.ups == 1, "cancellation posts the up before asynchronous settling")
        await shutdownScene.session.finish()
        await shutdownScene.session.finish()
        precondition(shutdownScene.ups == 1 && shutdownScene.leasesReleased == 1)
        shutdownScene.requireDeliverySettled()
    }

    @MainActor static func absoluteTimer() async throws {
        let scene = Scene()
        try await scene.begin(timeoutMs: 1_000)
        try await Task.sleep(for: .milliseconds(700))
        try await scene.move(x: 20)
        try await Task.sleep(for: .milliseconds(350))
        precondition(scene.ups == 1 && scene.leasesReleased == 1, "move must not renew the absolute gesture TTL")
        require(try await !scene.end())
    }

    /// Models a synchronous AX call occupying MainActor longer than the TTL.
    /// Only the event transport is observed; no input reaches the user's desktop.
    @MainActor static func blockedMainActorDeadline() async throws {
        let scene = Scene()
        try await scene.begin(timeoutMs: 1_000)
        blockMainActor(seconds: 1.65)
        let times = scene.log.times
        let down = times.first { $0.0 == .leftMouseDown }!.1
        let up = times.first { $0.0 == .leftMouseUp }?.1
        precondition(up != nil, "deadline mouse-up remained queued behind a synchronous AX read")
        precondition(up! - down < 1.3, "absolute drag timeout exceeded while MainActor was blocked")
        // The independent pair has posted mouse-up; MainActor expiry bookkeeping
        // has not resumed yet. Query the physical outcome, not the stale Held flag.
        let count = scene.events.count
        let state = try scene.session.state(["gestureId": scene.id])
        precondition(state["state"] as? String == "expired" && state["remainingMs"] as? Int == 0)
        precondition(state["endReason"] as? String == "expired" && scene.events.count == count)
        await scene.session.finish()
        require(try scene.session.state(["gestureId": scene.id])["endReason"] as? String == "expired")
        require(try await !scene.end())
        precondition(scene.ups == 1 && scene.leasesReleased == 1,
                     "deadline and explicit release must share exactly one mouse-up and lease return")
        print("blocked MainActor: held \(up! - down) seconds, exactly one mouse-up")
    }

    static func blockMainActor(seconds: TimeInterval) { Thread.sleep(forTimeInterval: seconds) }

    @MainActor static func deadlineRacesWithMoveAndRelease() async throws {
        for iteration in 0..<12 {
            let log = EventLog()
            let source = CGEventSource(stateID: .privateState)!
            let pair = NativeDragPair(postRelease: { log.append($0) })
            func event(_ type: CGEventType, x: Double) -> CGEvent {
                CGEvent(mouseEventSource: source, mouseType: type,
                        mouseCursorPosition: CGPoint(x: x, y: 20), mouseButton: .left)!
            }
            try pair.press(event(.leftMouseDown, x: 10), release: event(.leftMouseUp, x: 10),
                           timeout: 0.010, post: log.append, onExpiry: {})
            let release = Task { @MainActor in
                try? await Task.sleep(for: .milliseconds(8 + iteration % 5))
                pair.release(post: log.append)
            }
            // Several sends deliberately compete with the independent deadline.
            for step in 0..<6 {
                try await Task.sleep(for: .milliseconds(2))
                do { try pair.send(event(.leftMouseDragged, x: 11 + Double(step)), post: log.append) }
                catch { break }
            }
            await release.value
            await pair.settle()
            pair.release(post: log.append)
            let events = log.events
            precondition(events.filter { $0.type == .leftMouseUp }.count == 1)
            precondition(events.last?.type == .leftMouseUp, "dragged event appeared after terminal mouse-up")
            precondition(events.last?.location == events.dropLast().last?.location,
                         "mouse-up must use the last actually submitted point")
        }
    }

    @MainActor static func endedTimerCannotReleaseNextGesture() async throws {
        let scene = Scene()
        try await scene.begin(timeoutMs: 1_000)
        try await Task.sleep(for: .milliseconds(800))
        require(try await scene.end())
        let next = UUID().uuidString
        try await scene.begin(timeoutMs: 1_000, id: next)
        try await Task.sleep(for: .milliseconds(300))
        precondition(scene.downs == 2 && scene.ups == 1 && scene.leasesReleased == 1,
                     "the old absolute timer released a replacement gesture")
        require(try await scene.end(next))
        precondition(scene.ups == 2 && scene.leasesReleased == 2)
    }

    @MainActor static func requestLifetimeAndSharingStop() async throws {
        let scene = Scene()
        try await scene.begin()
        scene.session.operationClosed(success: true, reason: "finished")
        scene.session.operationClosed(success: false, reason: "sharing_stopped")
        precondition(scene.downs == 1 && scene.ups == 0 && scene.leasesReleased == 0,
                     "capture revocation must not close independently authorized global input")
        try await scene.move(x: 21)

        let lifetime = RequestLifetime()
        var deadlineReported = false
        require(lifetime.start(timeoutMs: 30, onTimeout: { scene.session.stop() }) {
            lifetime.preserveGlobalInputOnSharingStop()
            lifetime.cancelActive(.sharingStopped)
            precondition(!Task.isCancelled && lifetime.cancellation == nil)
            do { try await Task.sleep(for: .seconds(1)) } catch {
                if case .deadline? = lifetime.cancellation { deadlineReported = true }
            }
        })
        try await Task.sleep(for: .milliseconds(100))
        precondition(deadlineReported && scene.ups == 1 && scene.leasesReleased == 1,
                     "request deadline must release the held pair before explicit cleanup")
        await scene.session.finish()

        let failedRead = Scene()
        try await failedRead.begin()
        failedRead.session.operationClosed(success: false, reason: "deadline_exceeded")
        precondition(failedRead.ups == 1, "failed observation must release the held input immediately")
        require(try failedRead.session.state(["gestureId": failedRead.id])["endReason"] as? String == "operation_failed")
        await failedRead.session.finish()
        precondition(failedRead.leasesReleased == 1)
    }

    @MainActor static func deadlineWinsDuringReleasePreflight() async throws {
        let scene = Scene()
        try await scene.begin(timeoutMs: 1_000)
        let accepted = scene.accepted
        var releaseDispatches = 0
        let released = try await scene.session.end(
            parameters: ["gestureId": scene.id],
            onDispatch: { Thread.sleep(forTimeInterval: 1.1) },
            onPosted: { scene.accepted += 1 }, onRelease: { releaseDispatches += 1 })
        precondition(!released && releaseDispatches == 0 && scene.accepted == accepted,
                     "the deadline's mouse-up must not be attributed to explicit release")
        precondition(scene.ups == 1 && scene.leasesReleased == 1)
        let state = try scene.session.state(["gestureId": scene.id])
        precondition(state["state"] as? String == "expired")
        precondition(state["releaseDispatch"] as? String == "dispatched")
    }

    @MainActor static func malformedRequests() async throws {
        let scene = Scene()
        for timeout: Any in [true, 0, 999, 60_001, 1500.5, "30000"] {
            var request = scene.parameters()
            request["timeoutMs"] = timeout
            expectFailure {
                _ = try scene.session.admit(kind: "drag_begin", parameters: request, globalInput: true, writable: true)
            }
        }
        var request = scene.parameters()
        request["timeoutMs"] = 30_000
        request["x"] = Double.infinity
        expectFailure {
            _ = try scene.session.admit(kind: "drag_begin", parameters: request, globalInput: true, writable: true)
        }
        request["x"] = 10
        expectFailure {
            _ = try scene.session.admit(kind: "drag_begin", parameters: request, globalInput: false, writable: true)
        }
        precondition(scene.events.isEmpty && scene.leasesTaken == 0)
    }

    /// A timer can be ready before cancellation, with its continuation still
    /// queued behind the operation's completion on MainActor. Deliver that
    /// continuation explicitly so this regression does not depend on timing.
    @MainActor static func completedRequestDeadlineIsIgnored() async throws {
        for replacement in [false, true] {
            let scene = Scene()
            try await scene.begin()
            var timeoutContinuation: CheckedContinuation<Void, Never>?
            var timeoutReturned = false
            let lifetime = RequestLifetime(waitForDeadline: { _ in
                await withCheckedContinuation { timeoutContinuation = $0 }
                timeoutReturned = true
            })
            var operationContinuation: CheckedContinuation<Void, Never>?
            var replacementFinished = false
            var timeouts = 0
            require(lifetime.start(timeoutMs: 1, onTimeout: {
                timeouts += 1
                scene.session.stop()
            }) {
                await withCheckedContinuation { operationContinuation = $0 }
            })
            while timeoutContinuation == nil || operationContinuation == nil { await Task.yield() }
            operationContinuation!.resume()
            operationContinuation = nil
            // start succeeds only after the old operation's defer has cleared
            // active and cancelled its timer. The next operation remains live.
            while !lifetime.start({
                await withCheckedContinuation { operationContinuation = $0 }
                precondition(!Task.isCancelled, "old deadline cancelled a later request")
                replacementFinished = true
            }) { await Task.yield() }
            while operationContinuation == nil { await Task.yield() }
            if !replacement {
                operationContinuation!.resume()
                operationContinuation = nil
                // The operation and its enclosing defer finish on MainActor
                // without another suspension after publishing this flag.
                while !replacementFinished { await Task.yield() }
            }
            timeoutContinuation!.resume()
            timeoutContinuation = nil
            // Returning from the injected wait and the deadline decision run
            // in the same MainActor turn, with no intervening suspension.
            while !timeoutReturned { await Task.yield() }
            precondition(timeouts == 0 && scene.ups == 0,
                         "a completed request's timer released an independently held gesture")
            precondition(lifetime.cancellation == nil, "old deadline affected the current request")
            operationContinuation?.resume()
            while !replacementFinished { await Task.yield() }
            _ = try await scene.end()
        }
    }

    static func addressedEndpointContracts() throws {
        let target: [String: Any] = [
            "session": "test", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": "node", "capture": NSNull()
        ]
        let element: [String: Any] = ["element": target]
        var destination = target
        destination["node"] = "destination-node"
        let otherElement: [String: Any] = ["element": destination]
        let pixel: [String: Any] = ["x": 1036, "y": 679]
        // The rebased backend has its own addressed execution route. Do not
        // restore the old backend's blanket unsupported-operation workaround.
        for endpoints in [["from": element, "to": pixel], ["from": pixel, "to": element],
                          ["from": element, "to": otherElement]] {
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: "drag", parameters: endpoints, foreground: false)
            precondition(request.kind == .drag && request.addressedDrag != nil && request.start == nil)
            do {
                _ = try NativePointerIntent(
                    unit: "pointer_sequence", kind: "drag", parameters: endpoints, foreground: false, screen: true)
                preconditionFailure("addressed drag silently became global input")
            } catch let error as DriverError { precondition(error.code == .invalidRequest) }
        }
        let pointDrag = try NativePointerIntent(
            unit: "pointer_sequence", kind: "drag",
            parameters: ["fromX": 10, "fromY": 20, "toX": 30, "toY": 20], foreground: false)
        precondition(pointDrag.addressedDrag == nil && pointDrag.start == CGPoint(x: 10, y: 20))
    }
}
