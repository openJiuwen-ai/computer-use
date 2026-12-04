// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

// Compile the real Driver, RequestLifetime and drag owner. Only the desktop
// receiver is substituted; this harness never starts capture or posts input.
// Cancellation fan-out and NativeOperation's observe/stop/foreground-return
// methods are copied verbatim by the runner; only OS receiver ports are faked.
@MainActor enum NativeIsolatedDesktop {
    static let isConfigured = false
    static let isRevoked = false
    static func bind() throws -> [String: Any] { [:] }
    static func requireCurrent() throws {}
}
@MainActor final class WindowSharing {
    let pickerOnly: Bool
    init(pickerOnly: Bool) { self.pickerOnly = pickerOnly }
    static var userStopFailure: DriverError { DriverError("capture revoked", code: .desktopUnavailable) }
}
struct WindowCaptureRefused: Error {}
struct PickerCaptureStartup { let enabled: Bool; let windows: [CGWindowID] }
@MainActor final class PickerCaptureSetup {
    init(sharing: WindowSharing) {}
    func close() async {}
    func begin(_ windows: [CGWindowID]) {}
}
@MainActor final class NativeDesktopState {
    final class Pointer { func shutdown() {} }
    let sharing: WindowSharing
    let pointer = Pointer()
    var effectPossible = false
    init(sharing: WindowSharing) { self.sharing = sharing }
    func configureInputAuthorization(globalInputAllowed: Bool) {}
    func beginRequest() {}
}
enum NativeObservationEncoding {
    struct Publication { func record() -> [String: Any] { [:] } }
}
enum NativeObservationLine {
    static func encode(_ observation: NativeObservationEncoding.Publication, id: Int64, session: String,
                       version: Int) -> Data? { nil }
}
enum NativeCommandResult {
    case fields([String: Any]), observation(NativeObservationEncoding.Publication)
}
enum DriverPipeline { static func validate(_ method: String) throws {} }

@MainActor final class PendingClick {
    enum State { case active, observingClick, returningForeground, stopping, closed }
    struct Request { let globalInput = false }
    @MainActor final class ForegroundReceiver {
        let canFinishAfterObservation = true
        var returns = 0
        func finishAfterObservation(receipt: NativeExecutionReceipt) async throws { returns += 1 }
    }
    var state = State.active
    var busy = false
    let writable = true
    let request = Request()
    let intent = "click"
    let token = "completed-click"
    let target: [String: Any] = [:]
    let inputStarted = true
    let receiver = ForegroundReceiver()
    lazy var clickForegroundScope: ForegroundReceiver? = receiver
    var stopReason: String?
    var cleanup = "complete"
    var timer: Task<Void, Never>?
    func cancelActive() {}
    func close() { state = .closed; clickForegroundScope = nil }
    func recordUnconfirmedCleanup() { cleanup = "unknown" }
}
@MainActor final class NativeExecutionReceipt {
    var cleanup = "complete"
    let preparation: [String] = []
    init(target: [String: Any], onEffect: @escaping () -> Void) {}
    func recordCleanupUnknown() { cleanup = "unknown" }
}
@MainActor enum NativeInputAuthorization { static let globalInputAllowed = true }
@MainActor final class NativeInputActivity {
    enum Stage { case input, cleanup }
    @TaskLocal static var current: NativeInputActivity?
    @TaskLocal static var stage = Stage.input
    init(operation: String, step: Int, command: String, intent: String, target: [String: Any],
         globalInputAllowed: Bool) {}
    func finish(dispatch: String, cleanup: String) -> [String: Any] { [:] }
}

@MainActor final class NativeExecution {
    // The merged driver owns an independent preview service. Keep this
    // receiver inert: the timeout harness must not start capture or a viewer.
    @MainActor final class Preview {
        func stop() {}
        func configure(_ value: Any?, directory: Directory, sharing: WindowSharing) {}
    }
    struct Directory {}
    static var latest: NativeExecution?
    let preview = Preview()
    let directory = Directory()
    let drags = NativeDragSession()
    var current: PendingClick?
    let click = PendingClick()
    var retained: [String: PendingClick] = [:]
    var readCancelled = false

    init(state: NativeDesktopState, session: String, cancelActive: @escaping () -> Void,
         cancelForSharingStop: @escaping () -> Void) {
        retained["completed-click"] = click
        precondition(click.observeCompletedClick())
        Self.latest = self
    }
    func shutdown() async { await drags.finish() }
    func perform(_ method: String, _ raw: Any?, timeoutMs: Int) async throws -> NativeCommandResult {
        if method == "fixture" { return .fields([:]) }
        do { try await Task.sleep(for: .seconds(10)) }
        catch { readCancelled = Task.isCancelled; throw error }
        return .fields([:])
    }
}

@main struct NativeDriverTimeoutTest {
    final class EventLog: @unchecked Sendable {
        private let lock = NSLock()
        private var upCount = 0
        var ups: Int { lock.withLock { upCount } }
        func post(_ event: CGEvent) {
            if event.type == .leftMouseUp { lock.withLock { upCount += 1 } }
        }
    }

    @MainActor static func main() async throws {
        for heldDrag in [false, true] {
            let driver = Driver()
            driver.receive(try JSONSerialization.data(withJSONObject: [
                "version": 6, "id": 0, "method": "hello", "params": ["globalInputAllowed": true]
            ]))
            let session = Mirror(reflecting: driver).children.first { $0.label == "session" }!.value as! String
            // Lazy native execution is initialized by the first actual request.
            driver.receive(try JSONSerialization.data(withJSONObject: [
                "version": 6, "session": session, "id": 1, "method": "fixture", "params": [:], "timeoutMs": 10_000
            ] as [String: Any]))
            while NativeExecution.latest == nil { await Task.yield() }
            let native = NativeExecution.latest!
            let events = EventLog()
            if heldDrag {
                try await native.drags.begin(
                    parameters: ["gestureId": UUID().uuidString, "x": 10, "y": 20, "timeoutMs": 30_000],
                    source: CGEventSource(stateID: .privateState)!, takeDesktop: { {} }, check: {}, onDispatch: {},
                    post: events.post, postRelease: { events.post($0) }, onPosted: {})
            }
            driver.receive(try JSONSerialization.data(withJSONObject: [
                "version": 6, "session": session, "id": 2, "method": "read", "params": [:], "timeoutMs": 30
            ] as [String: Any]))
            while !native.readCancelled { await Task.yield() }
            precondition(native.click.state == .observingClick,
                         "an unrelated read timeout closed the completed click's foreground return")
            _ = try await native.click.finishForegroundReturn(onEffect: {})
            precondition(native.click.receiver.returns == 1, "preserved click must reach its foreground-return receiver")
            if heldDrag {
                await native.drags.finish()
                precondition(events.ups == 1, "read timeout must still release its held desktop drag")
            }
            NativeExecution.latest = nil
        }
        print("NativeDriverTimeout: read cancelled, pending click preserved, held drag released once")
    }
}
