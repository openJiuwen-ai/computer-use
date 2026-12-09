// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

// Compile the production operation seal and App drag-end branch against a
// recording recipient. No desktop input is posted; receiver loss is explicit.
enum WindowSharing {
    static var userStopFailure: DriverError { DriverError("capture revoked", code: .desktopUnavailable) }
}

@MainActor final class NativeForegroundResponsibility {
    @TaskLocal static var current: NativeForegroundResponsibility?
    init(check: @escaping @MainActor () throws -> Void) {}
}

@MainActor final class NativeOperation {
    enum State { case active, stopping, closed }
    struct Intent { let globalInput = false; let parameters: [String: Any] }
    let request: Intent
    let steps = RequestLedger()
    var state = State.active
    var busy = false
    var inputStarted = false
    var cleanup = "complete"
    let clickPreparationRequiresObservation = false
    var foregroundResponsibility: NativeForegroundResponsibility?
    var expireDuringReleaseCheck = false
    private var checks = 0
    init(id: String) { request = Intent(parameters: ["gestureId": id]) }
    func check(write: Bool) throws {
        checks += 1
        // execute's first check precedes admission. The second is the end
        // operation's preflight, after admission but before pair transition.
        if expireDuringReleaseCheck, checks == 2 { Thread.sleep(forTimeInterval: 1.1) }
    }
    func recordInputDispatch() { inputStarted = true }
    func stop(_ reason: String) { state = .stopping }
    func close() { state = .closed }
    // execute is generated verbatim from Runtime/NativeOperation.swift.
}

@MainActor final class FixtureReceipt {
    var dispatch = "notDispatched", detail = "", confirmation = "unavailable"
    var accepted = 0
    var errorCode: String?
    func recordAccepted() { accepted += 1 }
    var wire: [String: Any] {
        ["dispatch": dispatch, "cleanup": "complete", "detail": detail,
         "confirmation": confirmation, "errorCode": errorCode as Any? ?? NSNull()]
    }
}

@MainActor final class FixtureAccess {
    let drags: NativeDragSession
    var effects = 0
    init(drags: NativeDragSession) { self.drags = drags }
    func recordEffect() { effects += 1 }
}

enum ReleaseUnit {} // end is generated verbatim from NativeAppDragUnit.run.

final class Recipient: @unchecked Sendable {
    private let lock = NSLock()
    private var available = true
    private var posted = 0
    func disappear() { lock.withLock { available = false } }
    func post(_ event: CGEvent, willPost: () -> Void = {}) -> Bool {
        lock.withLock {
            guard available else { return false }
            willPost()
            posted += 1
            return true
        }
    }
    var count: Int { lock.withLock { posted } }
}

@main struct NativeAppDragReleaseReceiptTest {
    @MainActor static func main() async throws {
        for mode in ["alive", "gone", "duplicate", "expired", "expiry_race"] { try await run(mode) }
        print("NativeAppDragReleaseReceipt: live, missing, duplicate, expired and racing release pass the production operation seal")
    }

    @MainActor static func run(_ mode: String) async throws {
        let drags = NativeDragSession(), receiver = Recipient(), id = UUID().uuidString
        let scope = NativeDragSession.Scope(session: "s", instance: "a", rootWindow: "w", surface: "surface")
        let parameters: [String: Any] = ["gestureId": id, "x": 12.0, "y": 20.0,
                                         "timeoutMs": ["expired", "expiry_race"].contains(mode) ? 1_000 : 30_000]
        var leasesReleased = 0
        try await drags.begin(
            parameters: parameters, source: CGEventSource(stateID: .privateState)!,
            takeDesktop: { { leasesReleased += 1 } }, check: {}, onDispatch: {}, post: { _ in },
            postRelease: { _ in }, onPosted: {}, scope: scope, windowID: 41,
            releaseEvent: { event, willPost in receiver.post(event, willPost: willPost) },
            deadlineRelease: { event in receiver.post(event) })
        if mode == "gone" { receiver.disappear() }
        if mode == "duplicate" {
            _ = try await drags.end(parameters: ["gestureId": id], onDispatch: {}, onPosted: {}, scope: scope)
        }
        if mode == "expired" { try await Task.sleep(for: .milliseconds(1100)) }
        let before = receiver.count
        let op = NativeOperation(id: id), receipt = FixtureReceipt(), access = FixtureAccess(drags: drags)
        op.expireDuringReleaseCheck = mode == "expiry_race"
        let result = try await op.execute(step: 1, payload: Data("release".utf8)) {
            do { try await ReleaseUnit.end(operation: op, receipt: receipt, access: access, scope: scope) }
            catch { receipt.errorCode = String(describing: error) }
            return receipt.wire
        }
        let expectedInput = mode == "alive"
        precondition(result["dispatch"] as? String == (expectedInput ? "dispatched" : "notDispatched"))
        precondition(result["errorCode"] is NSNull && result["cleanup"] as? String == "complete")
        precondition(op.inputStarted == expectedInput && access.effects == (expectedInput ? 1 : 0))
        precondition(receipt.accepted == (expectedInput ? 1 : 0))
        precondition(receiver.count - before == (expectedInput || mode == "expiry_race" ? 1 : 0))
        precondition(leasesReleased == 1)
        let state = try drags.state(["gestureId": id])
        if mode == "expiry_race" { precondition(state["state"] as? String == "expired") }
        precondition(state["releaseDispatch"] as? String == (mode == "gone" ? "notDispatched" : "dispatched"))
        print(mode, result["dispatch"]!, "inputStarted", op.inputStarted, "releaseDispatch", state["releaseDispatch"]!)
    }
}
