// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// A lease spans the complete public operation, not just one RPC. Input units
/// own their local cleanup; the lease cannot be released while a unit is live.
@MainActor final class NativeOperation {
    lazy var searchFieldPress = NativeSearchFieldPress()
    let receiverFocus: NativeReceiverFocusHandoff?
    lazy var coldWindowCommand = NativeChromiumColdCommand()
    var keyboardPause: NativeKeyboardWindowHandoff.PauseBudget?
    var preparedPasteEditor: AXUIElement?
    /// Only a successful focus write to this operation's original layout editor is retained.
    var preparedReplacementEditor: (node: String, editor: AXUIElement)?
    var preparedWebEditor: NativePreparedWebEditor?
    var wheelPointHandoff: NativeElementPointerUnit.WheelPointHandoff?
    /// Only this operation can retain the popup witnessed before document selection.
    var conflictingKeyMenu: NativePresentedMenu.Proof?
    enum State: String { case active, observingClick, returningForeground, stopping, closed }
    private static let deadlineStop = "deadline_exceeded"
    private static let sharingStop = "sharing_stopped"
    let token = UUID().uuidString
    let openedAt: TimeInterval
    let deadline: TimeInterval
    let writable: Bool
    let request: NativeIntent
    private(set) var activityUse: NativeApplicationUse?
    private var inputWorkspace: SyntheticFocusCoordinator?
    var activityRow: NativeRowActivityCleanup.Selection?
    let clickContract: String?
    let intentEvidence: Bool
    let actionIntentOffers: Bool
    /// Advisory wire metadata is emitted only for an explicitly opted-in client.
    var intent: String { request.kind }
    let target: [String: Any]
    private(set) var state = State.active
    private(set) var busy = false
    private(set) var stopReason: String?
    private(set) var cleanup = "complete"
    private(set) var inputStarted = false
    private(set) var appChangeInputBaseline: NativeAppObserver.Stamp?
    private let appChangeBaseline: NativeAppObserver.Stamp?
    private let sampleAppChange: @MainActor () -> NativeAppObserver.Stamp?
    /// Non-controlling observers follow the complete public operation, across
    /// its inspect/prepare/execute RPCs, including expiry and cancellation.
    var onClose: ((Bool) -> Void)?
    private let steps = RequestLedger()
    private var timer: Task<Void, Never>?
    private var release: (() -> Void)?
    private var transferDesktop: (() -> DesktopLease?)?
    private var inputTarget: [String: Any]?
    private var inputWithin = [String]()
    private var releaseInputTarget: (() -> Void)?
    private var inputReferences = [String: () -> Void]()
    private var confirmedPreparation = Set<String>()
    private(set) var keyboardInsertionSelection: NativeTextSelection?
    private(set) var geckoTextProvider: NativeGeckoTextProvider.Proof?
    private var chromiumTextRecovery: NativeProviderTextValueEvidence.Proof?
    private(set) var addressedRangeEditRefused = false
    /// Shared across refreshed receiver declarations in this one paste.
    var clipboardInterrupted = false
    /// The operation owns original document evidence independently of the
    /// currently declared AX capability list.
    let actionDocuments = NativeActionDocumentContexts()
    /// This optional coordinate optimization is retired only for this public
    /// operation after a proven no-effect failure. It never becomes app state.
    let coordinateMenuPressAttempt = NativeCoordinateMenuPress.Attempt()
    /// Permits deferred image-point discovery for the same original button after
    /// its ordinary press failed before dispatch. Never retained across calls.
    var undispatchedButtonPress: String?
    let presentedPopupPress: NativePresentedPopupPress?
    private var clickPreparationRequiresObservation = false
    private(set) var didRevealClippedClickLeaf = false
    private(set) var didRevealTextPress = false
    var clickForegroundScope: NativeForegroundRestorationScope?
    private var earlyForegroundReturn: [String: Any]?
    private(set) var observedReturnTask: Task<Void, Never>?
    private var foregroundResponsibility: NativeForegroundResponsibility?
    var onForegroundClose: ((NativeForegroundResponsibility, Bool) -> Bool)?
    private let cancelActive: () -> Void
    private let now: () -> TimeInterval

    init(
        timeoutMs: Int, writable: Bool, intent: NativeIntent, target: [String: Any], clickContract: String? = nil, intentEvidence: Bool = false,
        actionIntentOffers: Bool = false,
        presentedPopupPress: NativePresentedPopupPress? = nil,
        appChangeBaseline: NativeAppObserver.Stamp? = nil,
        sampleAppChange: @escaping @MainActor () -> NativeAppObserver.Stamp? = { nil },
        foregroundResponsibility: NativeForegroundResponsibility? = nil,
        now: @escaping () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }, release: @escaping () -> Void,
        cancelActive: @escaping () -> Void, transferDesktop: (() -> DesktopLease?)? = nil
    ) {
        self.now = now
        self.openedAt = now()
        self.deadline = openedAt + Double(timeoutMs) / 1000
        self.writable = writable
        self.request = intent
        receiverFocus = ["insert", "replace", "paste"].contains(intent.kind) ? NativeReceiverFocusHandoff() : nil
        self.target = target
        self.clickContract = clickContract
        self.intentEvidence = intentEvidence
        self.actionIntentOffers = actionIntentOffers
        self.presentedPopupPress = presentedPopupPress
        self.appChangeBaseline = appChangeBaseline
        self.sampleAppChange = sampleAppChange
        self.foregroundResponsibility = foregroundResponsibility
        self.release = release
        self.transferDesktop = transferDesktop
        self.cancelActive = cancelActive
        timer = Task { @MainActor [weak self] in
            do { try await Task.sleep(for: .milliseconds(timeoutMs)) } catch { return }
            self?.stop(Self.deadlineStop)
        }
    }

    func beginActivity(_ scope: String, since epoch: UInt64?, using coordinator: SyntheticFocusCoordinator = .shared) throws {
        let use = NativeApplicationUse(scope: scope, operation: token)
        let current = try coordinator.begin(use, since: epoch, for: request)
        activityUse = use
        if current != nil { inputWorkspace = coordinator }
    }

    /// Only a staged press transfers the desktop lease beyond this
    /// operation. The connection's gesture owner then guarantees its release.
    func takeDesktopLease() throws -> DesktopLease {
        try check(write: true)
        guard request.kind == "drag_begin", let lease = transferDesktop?() else {
            throw DriverError("drag press has no transferable desktop lease", code: .invalidRequest)
        }
        transferDesktop = nil
        return lease
    }

    func check(write: Bool = false) throws {
        if now() >= deadline { stop(Self.deadlineStop) }
        guard state == .active || busy && (state == .returningForeground || state == .observingClick) else {
            // A directory recheck can finish after its read lease expires.
            // Preserve the recognized deadline so the SDK keeps collected
            // pixels and facts without treating a failed recheck as current.
            if !writable && stopReason == Self.deadlineStop { throw RequestDeadlineExceeded() }
            if stopReason == Self.sharingStop {
                try RequestDiagnostics.checkCancellation()
                throw WindowSharing.userStopFailure
            }
            throw DriverError(
                "native operation has ended (\(stopReason ?? state.rawValue)); no new input sent",
                code: .executionFailed, next: "read the target before starting a new operation")
        }
        guard !write || writable else {
            throw DriverError("a read operation cannot dispatch input", code: .invalidRequest)
        }
        try Task.checkCancellation()
        if write, let inputWorkspace, let activityUse {
            try inputWorkspace.checkWrite(activityUse, inputStarted: inputStarted)
        }
    }

    func inheritForeground(_ owner: NativeForegroundResponsibility) -> Bool {
        guard !request.globalInput, writable, foregroundResponsibility == nil else { return false }
        guard owner.resume(check: { [weak self] in
            guard let self else { throw CancellationError() }
            try self.check(write: true)
            try RequestDiagnostics.checkCancellation()
        }) else { return false }
        foregroundResponsibility = owner
        return true
    }

    /// One public operation may prepare its receiver in several units, but may
    /// cross the requested-input barrier only once. A compound unit (drag, text
    /// sequence) owns all its events and releases inside that one dispatch.
    func recordInputDispatch() { recordInputDispatch(checking: {}) }

    func recordInputDispatch(checking finalCheck: () throws -> Void) rethrows {
        // The optional order sample calls WindowServer. A new receiver or user
        // clipboard value during that read must be visible to the final check.
        if !inputStarted { foregroundResponsibility?.commandOrder?.observeBeforeInput() }
        try finalCheck()
        if !inputStarted, let armed = appChangeBaseline, let current = sampleAppChange(),
            current.session == armed.session, current.application == armed.application,
            current.incarnation == armed.incarnation {
            appChangeInputBaseline = current
        }
        // Compound keys/pointer trains retain the first requested-input epoch.
        // Preparation records never enter this barrier.
        inputStarted = true
        foregroundResponsibility?.recordRequestedInput()
    }

    /// Preparation owns helper cleanup even when no requested input is sent.
    func recordUnconfirmedCleanup() { cleanup = "unknown" }

    func preparationConfirmed(_ primitive: String) -> Bool { confirmedPreparation.contains(primitive) }

    /// The initial proved caret/selection belongs to the immutable addressed
    /// insertion. Later preparation or inspection may confirm it, never move it.
    func retainKeyboardInsertionSelection(_ selection: NativeTextSelection) {
        if keyboardInsertionSelection == nil { keyboardInsertionSelection = selection }
    }

    /// A live provider sample can qualify a route. Temporary loss of that
    /// sample must not revive a setter already excluded for this original edit.
    func retainGeckoTextProvider(_ proof: NativeGeckoTextProvider.Proof) {
        if geckoTextProvider == nil { geckoTextProvider = proof }
    }

    /// Reinspection can recover a missing proof only for the selected input target.
    func retainChromiumTextRecovery(_ original: NativeProviderTextValueEvidence.Proof, for target: [String: Any]) -> Bool {
        guard let inputTarget, NSDictionary(dictionary: inputTarget).isEqual(to: target) else { return false }
        if let chromiumTextRecovery { return chromiumTextRecovery == original }
        chromiumTextRecovery = original
        return true
    }

    func chromiumTextRecoveryProof(for target: [String: Any]) -> NativeProviderTextValueEvidence.Proof? {
        guard let chromiumTextRecovery, let inputTarget, NSDictionary(dictionary: inputTarget).isEqual(to: target)
        else { return nil }
        return chromiumTextRecovery
    }

    func recordAddressedRangeEditRefusal() {
        guard !inputStarted, cleanup == "complete" else { return }
        addressedRangeEditRefused = true
    }

    func confirmPreparation(_ primitive: String) throws {
        try check(write: true)
        guard !inputStarted else {
            throw DriverError("input already dispatched", code: .executionUnknown, effect: .possible)
        }
        confirmedPreparation.insert(primitive)
    }

    func recordClippedClickLeafReveal() { didRevealClippedClickLeaf = true }
    func recordTextPressReveal() { didRevealTextPress = true }

    /// The exact-hit obligation belongs to the input target fixed before the
    /// AX side effect. A read of another node does not inherit that obligation.
    func requiresRevealedLeafHit(_ value: [String: Any], within: [String]) -> Bool {
        guard didRevealClippedClickLeaf, let inputTarget, inputWithin == within else { return false }
        return NSDictionary(dictionary: inputTarget).isEqual(to: value)
    }

    func blockClickContinuation() { clickPreparationRequiresObservation = true }

    /// A window envelope permits local observation/selection of a node. It
    /// cannot expand into another surface, image, session or working document.
    func permits(_ value: [String: Any]) -> Bool {
        if NSDictionary(dictionary: target).isEqual(to: value) { return true }
        guard target["node"] is NSNull, target["capture"] is NSNull,
            ["session", "instance", "surface"].allSatisfy({ (target[$0] as? String)?.isEmpty == false }),
            (value["node"] as? String)?.isEmpty == false
        else { return false }
        var envelope = value
        envelope["node"] = NSNull()
        return NSDictionary(dictionary: target).isEqual(to: envelope)
    }

    /// Raw-node observation may explore already registered relations in this
    /// fixed surface. This grants no permission to redirect input or capture.
    func permitsObservation(_ value: [String: Any]) -> Bool {
        if permits(value) { return true }
        guard target["capture"] is NSNull, value["capture"] is NSNull, (target["node"] as? String)?.isEmpty == false,
            (value["node"] as? String)?.isEmpty == false,
            ["session", "instance", "surface"].allSatisfy({ (target[$0] as? String)?.isEmpty == false })
        else { return false }
        var observed = value
        observed["node"] = target["node"]
        return NSDictionary(dictionary: target).isEqual(to: observed)
    }

    /// Keep selected native helpers alive through preparation and delivery.
    /// A new editor can be selected only before requested input begins; this
    /// does not alter the requested owner fixed by bindInputTarget.
    func retainInputReference(_ ref: String, retain: () -> (() -> Void)?) throws {
        try check(write: true)
        guard !inputStarted else {
            throw DriverError("input already dispatched", code: .executionUnknown, effect: .possible)
        }
        if inputReferences[ref] != nil { return }
        guard inputReferences.count < 16 else {
            throw DriverError("input reference budget exhausted", code: .inputUnavailable)
        }
        guard let release = retain() else { throw DriverError("selected editor expired", code: .staleTarget) }
        inputReferences[ref] = release
    }

    /// Selection happens once, before the first preparation/input unit. A
    /// temporary failure cannot change the requested control to a sibling.
    func bindInputTarget(_ value: [String: Any], within: [String] = [], retain: () -> (() -> Void)?) throws {
        try check(write: true)
        guard permits(value) else {
            throw DriverError("input target is outside the operation scope", code: .staleTarget)
        }
        if let inputTarget {
            guard NSDictionary(dictionary: inputTarget).isEqual(to: value), inputWithin == within else {
                throw DriverError("the operation already selected a different input target", code: .staleTarget)
            }
            return
        }
        guard let release = retain() else { throw DriverError("selected input target expired", code: .staleTarget) }
        inputTarget = value
        inputWithin = within
        releaseInputTarget = release
    }

    /// Async collection also retains the operation until the native await has
    /// stopped. Expiry cannot release its references underneath a live capture.
    func observe<T>(_ body: @MainActor () async throws -> T) async throws -> T {
        try await observeBeforePublication { check in
            let value = try await body()
            try check()
            return value
        }
    }

    /// A resource-producing observation checks delivery while its resources
    /// are still provisional. The operation stays busy through the whole read.
    func observeBeforePublication<T>(
        _ body: @MainActor (_ check: @MainActor () throws -> Void) async throws -> T
    ) async throws -> T {
        try await withActiveUnit(write: false) { try await body { try self.check() } }
    }

    /// Keep native resources alive during a single read or lifecycle command.
    func withActiveUnit<T>(write: Bool, _ body: @MainActor () async throws -> T) async throws -> T {
        try check(write: write)
        guard !busy else { throw DriverError("another native unit is running", code: .invalidRequest) }
        busy = true
        defer {
            busy = false
            if state == .stopping { close() }
        }
        return try await body()
    }

    /// The result contains the unit's effect journal even on native failure.
    /// Protocol validation happens before admission; unit failures are values.
    func execute(
        step: Int64, payload: Data, body: @MainActor () async -> [String: Any]
    ) async throws -> [String: Any] {
        if request.globalInput { RequestDiagnostics.lifetime?.preserveGlobalInputOnSharingStop() }
        // A duplicate completed step can be retrieved after finish/expiry. It
        // must never re-enter a native API, including after result eviction.
        switch steps.begin(id: step, request: payload) {
        case .replay(let data):
            guard let result = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                throw DriverError("invalid retained native result", code: .executionUnknown)
            }
            if let rejection = result["rejection"] as? [String: String] {
                throw DriverError(
                    rejection["detail"] ?? "native step was rejected",
                    code: FailureCode(rawValue: rejection["code"] ?? "") ?? .executionFailed,
                    effect: FailureEffect(rawValue: rejection["effect"] ?? "none"))
            }
            return result
        case .inProgress:
            throw DriverError("native step is still running; no duplicate input sent", code: .executionUnknown)
        case .expired: throw DriverError("native step result expired; no duplicate input sent", code: .executionUnknown)
        case .conflict: throw DriverError("native step id reused with different content", code: .invalidRequest)
        case .start: break
        }
        do {
            try check(write: true)
            guard !busy else { throw DriverError("another native unit is running", code: .invalidRequest) }
            guard !inputStarted else {
                throw DriverError(
                    "this operation already dispatched input; no further unit may replay it", code: .executionUnknown,
                    effect: .possible)
            }
            guard !clickPreparationRequiresObservation else {
                throw DriverError(
                    "preparation changed or may have changed the original click context",
                    code: .executionUnknown, effect: .possible)
            }
        } catch {
            // Record rejected steps too. A later RPC must not revive this ID.
            let result: [String: Any] = [
                "rejection": [
                    "detail": String(describing: error),
                    "code": ((error as? ClassifiedFailure)?.code ?? .executionFailed).rawValue,
                    "effect": ((error as? DriverError)?.effect ?? .none).rawValue
                ]
            ]
            let data = try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
            steps.finish(id: step, response: data)
            throw error
        }
        busy = true
        defer {
            busy = false
            if state == .stopping { close() }
        }
        if !request.globalInput, foregroundResponsibility == nil {
            foregroundResponsibility = NativeForegroundResponsibility(check: { [weak self] in
                guard let self else { throw CancellationError() }
                try self.check(write: true)
                try RequestDiagnostics.checkCancellation()
            })
        }
        let result = await NativeForegroundResponsibility.$current.withValue(foregroundResponsibility) {
            await body()
        }
        // Defensive sealing also covers a unit that reported dispatch but
        // omitted its early barrier. Invalid results quarantine the executor.
        guard let dispatch = result["dispatch"] as? String,
            ["notDispatched", "dispatched", "partial", "unknown"].contains(dispatch),
            let cleaned = result["cleanup"] as? String, ["complete", "failed", "unknown"].contains(cleaned),
            !inputStarted || dispatch != "notDispatched"
        else {
            cleanup = "unknown"
            stop("invalid_native_result")
            throw DriverError(
                "native unit returned inconsistent dispatch/cleanup evidence", code: .executionUnknown,
                effect: .possible)
        }
        if dispatch != "notDispatched" { inputStarted = true }
        if let value = result["cleanup"] as? String, value != "complete" {
            cleanup = value
            stop("cleanup_unconfirmed")
        }
        do {
            let data = try JSONSerialization.data(
                withJSONObject: result, options: [.sortedKeys, .withoutEscapingSlashes])
            steps.finish(id: step, response: data)
            return result
        } catch {
            cleanup = "unknown"
            stop("invalid_native_result")
            throw DriverError(
                "native result could not be retained", code: .executionUnknown, effect: .possible)
        }
    }

    func stop(_ reason: String) {
        guard state != .closed else { return }
        stopReason = stopReason ?? reason
        state = .stopping
        timer?.cancel()
        timer = nil
        if let observedReturnTask {
            // Only the writer's return is ours. A concurrent read owns its
            // own cancellation channel and may already be collecting pixels.
            observedReturnTask.cancel()
            if !busy { close() }
        } else if busy { cancelActive() } else { close() }
    }

    func stopForSharingRevocation() {
        if !request.globalInput { stop(Self.sharingStop) }
    }

    /// A caller may finish after a successful preparation without selecting a
    /// dispatch unit. Settle its order under this same live lease and budget.
    func finishPreparedCommandWindow(onEffect: @escaping () -> Void) async {
        guard !busy, state == .active, let owner = foregroundResponsibility, owner.commandOrder != nil else { return }
        busy = true
        defer {
            busy = false
            if state == .stopping { close() }
        }
        let receipt = NativeExecutionReceipt(target: target, onEffect: onEffect)
        await owner.finishCommandWindowOrder(keepForKey: false, deadline: deadline, receipt: receipt)
        if receipt.cleanup != "complete" { recordUnconfirmedCleanup() }
    }

    /// During a public click's optional postwrite observation this writer
    /// keeps its existing desktop lease. Independent reads need no such lease.
    func observeCompletedClick() -> Bool {
        guard state == .active, !busy, writable, !request.globalInput, intent == "click",
              inputStarted, cleanup == "complete", clickForegroundScope?.canFinishAfterObservation == true
        else { return false }
        state = .observingClick
        return true
    }

    /// An application may activate while the client is reading the result.
    /// Act only on this writer's switch and lease. Do not give a read an
    /// effect, run work between public calls or require another client RPC.
    func observeForegroundDuringRead() {
        let lifetime = RequestDiagnostics.lifetime, id = RequestDiagnostics.id
        let allowed = NativeInputAuthorization.globalInputAllowed
        foregroundResponsibility?.onTargetActivation = { [weak self] in
            guard let self, self.state == .observingClick, !self.busy, self.observedReturnTask == nil,
                  self.earlyForegroundReturn == nil else { return }
            self.observedReturnTask = Task { @MainActor [weak self] in
                guard let self else { return }
                defer { self.observedReturnTask = nil }
                guard !Task.isCancelled, self.state == .observingClick, lifetime?.disconnected != true,
                      self.clickForegroundScope?.needsReturnDuringObservation == true else { return }
                await RequestDiagnostics.$id.withValue(id) {
                    await RequestDiagnostics.$deadline.withValue(self.deadline) {
                        await NativeInputAuthorization.$globalInputAllowed.withValue(allowed) {
                            _ = try? await self.finishForegroundReturn(onEffect: {}, duringObservation: true)
                        }
                    }
                }
            }
        }
    }

    func finishForegroundReturn(onEffect: @escaping () -> Void, duringObservation: Bool = false) async throws -> [String: Any] {
        if !duringObservation, let pending = observedReturnTask {
            await withTaskCancellationHandler(operation: { await pending.value }, onCancel: { pending.cancel() })
        }
        guard state == .observingClick, !busy, let scope = clickForegroundScope else {
            throw DriverError("no pending foreground return for this click", code: .staleTarget)
        }
        if !duringObservation { state = .returningForeground }
        busy = true
        defer {
            busy = false
            if !duringObservation || state == .stopping { stop("finished") }
        }
        // Publish the same receipt once, keeping the write lease through
        // the caller's observation without a second activation attempt.
        if let earlyForegroundReturn { return earlyForegroundReturn }
        let receipt = NativeExecutionReceipt(target: target, onEffect: onEffect)
        let activity = NativeInputActivity(operation: token, step: 0, command: "finishForegroundReturn", intent: intent,
                                          target: target, globalInputAllowed: NativeInputAuthorization.globalInputAllowed)
        let result = await NativeInputActivity.$current.withValue(activity) {
            await NativeInputActivity.$stage.withValue(.cleanup) {
                do {
                    try await scope.finishAfterObservation(receipt: receipt)
                } catch {
                    receipt.recordCleanupUnknown()
                }
                if receipt.cleanup != "complete" { recordUnconfirmedCleanup() }
                return ["impact": activity.finish(dispatch: "notDispatched", cleanup: receipt.cleanup),
                        "preparation": receipt.preparation, "cleanup": receipt.cleanup] as [String: Any]
            }
        }
        if duringObservation { earlyForegroundReturn = result }
        return result
    }

    var windowCatalogue: WindowCataloguePreparation?
    var observationVisibility: PasteVisibilityLease?

    func finishObservationVisibility() async -> Bool {
        guard !busy, state == .active, let visibility = observationVisibility else { return true }
        observationVisibility = nil
        busy = true
        defer {
            busy = false
            if state == .stopping { close() }
        }
        return await visibility.stop()
    }

    func finish() -> String {
        stop("finished")
        return busy ? "unknown" : cleanup
    }

    private func close() {
        guard !busy, state != .closed else { return }
        state = .closed
        keyboardPause?.stop()
        keyboardPause = nil
        clickForegroundScope = nil
        earlyForegroundReturn = nil
        observedReturnTask = nil
        foregroundResponsibility?.onTargetActivation = nil
        windowCatalogue?.cancel()
        windowCatalogue = nil
        observationVisibility?.release()
        observationVisibility = nil
        if let order = foregroundResponsibility?.commandOrder {
            foregroundResponsibility?.commandOrder = nil
            if order.hasOutstandingCrossing {
                recordUnconfirmedCleanup()
                diagnose(["kind": "command_window_order", "phase": "operationClosed", "window": order.window,
                          "reason": stopReason ?? "closed", "outcome": "unknown"])
            }
        }
        if let owner = foregroundResponsibility,
            onForegroundClose?(owner, stopReason == "finished" && cleanup == "complete") != true { owner.stop() }
        onForegroundClose = nil
        actionDocuments.clear()
        timer?.cancel()
        timer = nil
        let notify = onClose
        onClose = nil
        notify?(stopReason == "finished" && cleanup == "complete")
        // Unknown paired cleanup retires the connection. Keep the physical
        // desktop lease until its executor exits rather than admitting a peer.
        if cleanup == "complete" {
            let references = inputReferences
            inputReferences.removeAll()
            references.values.forEach { $0() }
            let input = releaseInputTarget
            releaseInputTarget = nil
            input?()
            let callback = release
            release = nil
            transferDesktop = nil
            callback?()
        }
    }
}
