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
    @MainActor final class Scene {
        let session: NativeDragSession
        let id = UUID().uuidString
        let source = CGEventSource(stateID: .privateState)!
        var events = [CGEvent]()
        var leasesTaken = 0
        var leasesReleased = 0
        var dispatches = 0
        var accepted = 0

        init(now: @escaping () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }) {
            session = NativeDragSession(now: now)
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
                takeDesktop: { self.leasesTaken += 1; return { self.leasesReleased += 1 } },
                check: { try Task.checkCancellation() }, onDispatch: { self.dispatches += 1 },
                post: { self.events.append($0) }, onPosted: { self.accepted += 1 })
        }
        func move(x: Double, y: Double = 20.5) async throws {
            try await session.move(parameters: parameters(x: x, y: y), check: { try Task.checkCancellation() },
                                   onDispatch: { self.dispatches += 1 }, onPosted: { self.accepted += 1 })
        }
        func end(_ id: String? = nil) async throws -> Bool {
            try await session.end(parameters: ["gestureId": id ?? self.id],
                                  onDispatch: { self.dispatches += 1 }, onPosted: { self.accepted += 1 })
        }
    }

    static func require(_ value: Bool) { precondition(value) }

    @MainActor static func expectFailure(_ body: () throws -> Void) {
        do { try body(); preconditionFailure("expected no-effect rejection") } catch {}
    }

    @MainActor static func main() async throws {
        try await heldObservationAdjustmentAndRelease()
        try await expiredAndStaleHandles()
        try await cancellationAndShutdown()
        try await requestLifetimeAndSharingStop()
        try await completedRequestDeadlineIsIgnored()
        try await absoluteTimer()
        try await malformedRequests()
        try addressedEndpointContracts()
        print("NativeDragSession: held observation, adjustment, release, stale handles, TTL, cancellation and validation passed")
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
        let beginScene = Scene()
        let begin = Task { @MainActor in try await beginScene.begin() }
        try await Task.sleep(for: .milliseconds(20))
        begin.cancel()
        do { try await begin.value; preconditionFailure("cancelled begin succeeded") } catch {}
        precondition(beginScene.downs == 1 && beginScene.ups == 1 && beginScene.leasesReleased == 1)

        let moveScene = Scene()
        try await moveScene.begin()
        let move = Task { @MainActor in try await moveScene.move(x: 1000) }
        try await Task.sleep(for: .milliseconds(30))
        move.cancel()
        do { try await move.value; preconditionFailure("cancelled move succeeded") } catch {}
        precondition(moveScene.downs == 1 && moveScene.ups == 1 && moveScene.leasesReleased == 1)
        let lastDrag = moveScene.events.last { $0.type == .leftMouseDragged }!
        precondition(moveScene.events.last!.location == lastDrag.location)

        let shutdownScene = Scene()
        try await shutdownScene.begin()
        shutdownScene.session.stop()
        precondition(shutdownScene.ups == 1, "cancellation posts the up before asynchronous settling")
        await shutdownScene.session.finish()
        await shutdownScene.session.finish()
        precondition(shutdownScene.ups == 1 && shutdownScene.leasesReleased == 1)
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
        await failedRead.session.finish()
        precondition(failedRead.leasesReleased == 1)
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
