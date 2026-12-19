// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

// Production ReadPipeline, NativeOperation lifecycle and AX budget functions
// are compiled by the runner. These fixtures replace only native receivers.
enum WindowSharing {
    static var userStopFailure: DriverError { DriverError("capture stopped", code: .desktopUnavailable) }
}
enum NativeCommandResult { case fields([String: Any]) }
enum AXRead<Value> { case value(Value), unavailable(AXError) }
enum ElementIdentity { struct Facts {} }
enum NativeInspectQuery {
    case nodes, surfaces
    var observesNodes: Bool { self == .nodes }
    init(_ raw: Any?) throws {
        self = ((raw as? [String: Any])?["kind"] as? String) == "nodes" ? .nodes : .surfaces
    }
}
@MainActor struct NativeQueryAccess { let read: (NativeReadRequest) throws -> NativeCommandResult }
@MainActor enum ReadPipeline {
    static func collect(_ request: NativeReadRequest, access: NativeQueryAccess) async throws -> NativeCommandResult {
        let result = try access.read(request)
        try request.operation.check()
        return result
    }
}
enum AXMessaging {
    static let timeoutSeconds: Float = 2
    final class State: @unchecked Sendable {
        private let lock = NSLock()
        private var timeout: Float = 2
        var value: Float { lock.withLock { timeout } }
        func set(_ value: Float) { lock.withLock { timeout = value } }
    }
    private static let state = State()
    static var configured: Float { state.value }
    static func configure(_ element: AXUIElement, timeout: Float = timeoutSeconds) -> AXError {
        state.set(timeout)
        return .success
    }
}

@MainActor final class NativeOperation {
    enum State: String { case active, observingClick, returningForeground, stopping, closed }
    static let deadlineStop = "deadline_exceeded"
    static let sharingStop = "sharing_stopped"
    final class Workspace { func checkWrite(_ use: String, inputStarted: Bool) throws {} }
    final class Catalogue {
        private(set) var cancellations = 0
        func cancel() { cancellations += 1 }
    }
    final class Visibility { func release() {} }
    final class KeyboardPause { func stop() {} }
    final class Documents { func clear() {} }
    final class Order { var hasOutstandingCrossing = false; let window = 0 }
    final class Foreground {
        var commandOrder: Order?
        var onTargetActivation: (@MainActor () -> Void)?
        func stop() {}
    }
    let now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
    let deadline: TimeInterval
    let writable = false
    var state = State.active
    var busy = false
    var stopReason: String?
    var cleanup = "complete"
    var inputStarted = false
    var inputWorkspace: Workspace?
    var activityUse: String?
    var clickForegroundScope: Any?
    var earlyForegroundReturn: [String: Any]?
    var observedReturnTask: Task<Void, Never>?
    var keyboardPause: KeyboardPause?
    var windowCatalogue: Catalogue?
    var observationVisibility: Visibility?
    var foregroundResponsibility: Foreground?
    var onForegroundClose: ((Foreground, Bool) -> Bool)?
    let actionDocuments = Documents()
    var timer: Task<Void, Never>?
    var onClose: ((Bool) -> Void)?
    var inputReferences = [String: () -> Void]()
    var releaseInputTarget: (() -> Void)?
    var release: (() -> Void)?
    var transferDesktop: (() -> Void)?
    init(timeoutMs: Int = 10_000) {
        deadline = ProcessInfo.processInfo.systemUptime + Double(timeoutMs) / 1000
    }
    func cancelActive() {}
    func recordUnconfirmedCleanup() { cleanup = "unknown" }
    func permits(_ target: [String: Any]) -> Bool { true }
    func permitsObservation(_ target: [String: Any]) -> Bool { true }
}

@main struct NativeOptionalObservationTest {
    final class EventLog: @unchecked Sendable {
        private let lock = NSLock()
        private var releases = 0
        var ups: Int { lock.withLock { releases } }
        func post(_ event: CGEvent) {
            if event.type == .leftMouseUp { lock.withLock { releases += 1 } }
        }
    }
    @MainActor static func main() async throws {
        let anchored = identityFallbackTimeout(anchoredRoot: true, branchSeconds: nil)
        let branch = identityFallbackTimeout(anchoredRoot: nil, branchSeconds: 0.020)
        precondition(anchored > 0 && anchored <= 0.045, "optional identity fallback widened the 45ms ceiling")
        precondition(branch > 0 && branch <= 0.020, "optional identity fallback widened its branch deadline")
        for kind in ["surfaces", "nodes"] {
            let drag = NativeDragSession(), events = EventLog(), gesture = UUID().uuidString
            try await drag.begin(
                parameters: ["gestureId": gesture, "x": 10, "y": 20, "timeoutMs": 30_000],
                source: CGEventSource(stateID: .privateState)!, takeDesktop: { {} }, check: {}, onDispatch: {},
                post: events.post, postRelease: { events.post($0) }, onPosted: {})
            let operation = NativeOperation()
            let catalogue = NativeOperation.Catalogue()
            operation.windowCatalogue = catalogue
            var closedSuccessfully: Bool?
            operation.onClose = { success in
                closedSuccessfully = success
                drag.operationClosed(success: success, reason: operation.stopReason)
            }
            let root = AXUIElementCreateApplication(getpid())
            let request: [String: Any] = ["operation": "read", "target": [:], "query": ["kind": kind],
                                          "observationBudgetMs": 100]
            do {
                _ = try await ReadPipeline.collect(request, operation: { _ in operation }, access: .init(read: { _ in
                    let value: String? = AXMessaging.optionalObservation(root, unavailable: nil) {
                        Thread.sleep(forTimeInterval: min(0.16, Double(AXMessaging.configured)))
                        return "late optional evidence"
                    }
                    return .fields(["value": value as Any])
                }))
                preconditionFailure("soft exhaustion returned late classification evidence")
            } catch let error as DriverError {
                precondition(error.code == .observationIncomplete && error.effect == nil,
                             "soft exhaustion must be a no-effect local observation gap")
            }
            precondition(operation.state == .active && events.ups == 0)
            precondition(RequestDiagnostics.observationBudget == nil && AXMessaging.configured == 2)
            precondition(operation.finish() == "complete" && closedSuccessfully == true && events.ups == 0,
                         "optional observation cleanup ended a separately held drag")
            precondition(catalogue.cancellations == 1 && operation.windowCatalogue == nil,
                         "read completion must retire its own pending window catalogue")
            try await drag.move(parameters: ["gestureId": gesture, "x": 35, "y": 20],
                                check: {}, onDispatch: {}, onPosted: {})
            _ = try await drag.end(parameters: ["gestureId": gesture], onDispatch: {}, onPosted: {})
            precondition(events.ups == 1)
        }
        // The old SDK path shortened the actual operation lifetime. Retain
        // that cleanup contract, and prove why optional work must not use it.
        let oldDrag = NativeDragSession(), oldEvents = EventLog()
        try await oldDrag.begin(
            parameters: ["gestureId": UUID().uuidString, "x": 10, "y": 20, "timeoutMs": 30_000],
            source: CGEventSource(stateID: .privateState)!, takeDesktop: { {} }, check: {}, onDispatch: {},
            post: oldEvents.post, postRelease: { oldEvents.post($0) }, onPosted: {})
        let shortOperation = NativeOperation(timeoutMs: 100)
        shortOperation.onClose = { success in
            oldDrag.operationClosed(success: success, reason: shortOperation.stopReason)
        }
        do {
            _ = try await ReadPipeline.collect(
                ["operation": "read", "target": [:], "query": ["kind": "nodes"]],
                operation: { _ in shortOperation }, access: .init(read: { _ in
                    Thread.sleep(forTimeInterval: 0.16)
                    return .fields([:])
                }))
            preconditionFailure("a truly expired operation must close")
        } catch is RequestDeadlineExceeded {
            precondition(shortOperation.stopReason == NativeOperation.deadlineStop)
        }
        precondition(shortOperation.state == .closed && oldEvents.ups == 1,
                     "old hard-budget route no longer reproduces its held-input cleanup")
        await oldDrag.finish()
        // A true request deadline remains authoritative even when a soft
        // budget has also elapsed; it cannot become a recoverable local gap.
        let operation = NativeOperation()
        do {
            _ = try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.005) {
                try await ReadPipeline.collect(
                    ["operation": "read", "target": [:], "query": ["kind": "nodes"], "observationBudgetMs": 20],
                    operation: { _ in operation }, access: .init(read: { _ in
                        Thread.sleep(forTimeInterval: 0.03)
                        throw ObservationBudgetExceeded()
                    }))
            }
            preconditionFailure("hard deadline was hidden by optional classification")
        } catch is RequestDeadlineExceeded {}
        print("NativeOptionalObservation: surfaces/nodes soft gap, successful finish, continued drag, one up; hard deadline preserved")
    }
}
