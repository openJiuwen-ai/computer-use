// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeApplicationActivityScopeTests: XCTestCase {
    func testLocalActivationPostIsSharedUntilTakeoverWithoutGrantingCleanup() async throws {
        let apps = [NSRunningApplication.current] + NSWorkspace.shared.runningApplications
        let app = try XCTUnwrap(apps.first { !$0.isTerminated && NativeProcessIdentity.read($0.processIdentifier) != nil })
        let target = BackgroundTarget(app)
        let process = try XCTUnwrap(target.capturedProcessIdentity)
        let path = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString).path
        var front = process.pid + 1
        func driver(_ notifications: NotificationCenter) -> SyntheticFocusCoordinator {
            SyntheticFocusCoordinator(workspaceNotifications: notifications, foregroundPID: { front },
                                      currentSession: { nil }) { process, existing in
                NativeSharedApplicationUse.join(process, existingOnly: existing, testPath: path)
            }
        }
        let notifications = NotificationCenter()
        let first = driver(NotificationCenter()), second = driver(notifications)
        let a = NativeApplicationUse(scope: "a", operation: "first")
        let b = NativeApplicationUse(scope: "b", operation: "next")
        try first.begin(a)
        try second.begin(b)
        NativeApplicationUse.$current.withValue(a) { first.retainUse(process) }
        NativeApplicationUse.$current.withValue(b) { second.retainUse(process) }
        XCTAssertNil(second.currentActivationPost(target))
        let epoch = try XCTUnwrap(first.submissionEpoch(process))
        first.recordLocalActivationPosted(target, process: process, form: .process, during: epoch)
        XCTAssertEqual(second.currentActivationPost(target), .process, "A second driver saw no AX report and would post again")
        notifications.post(name: NSWorkspace.didActivateApplicationNotification, object: nil,
                           userInfo: [NSWorkspace.applicationUserInfoKey: app])
        XCTAssertEqual(second.currentActivationPost(target), .process, "A queued notification cannot invalidate fresh preparation")
        front = process.pid
        XCTAssertNil(second.currentActivationPost(target))
        front = process.pid + 1
        XCTAssertNil(first.currentActivationPost(target), "A peer saw user takeover since the post")
        first.recordLocalActivationPosted(target, process: process, form: .process, during: epoch)
        XCTAssertNil(second.currentActivationPost(target), "Late post bookkeeping cannot undo observed takeover")
        first.finish(a)
        second.finish(b)
        let firstEnd = await first.end(a.scope)
        let lastEnd = await second.end(b.scope)
        XCTAssertEqual(firstEnd["deactivationsPosted"] as? Int, 0)
        XCTAssertEqual(lastEnd["deactivationsPosted"] as? Int, 0)
        await first.stop()
        await second.stop()
    }

    func testForegroundTakeoverSampleRevokesOldCleanupEvenWhenUserLeavesBeforeNotification() async throws {
        // XCTest's command-line host may lack an AppKit registration. Only
        // read the process identity; this test posts no input to the application.
        let apps = [NSRunningApplication.current] + NSWorkspace.shared.runningApplications
        let app = try XCTUnwrap(apps.first { !$0.isTerminated && NativeProcessIdentity.read($0.processIdentifier) != nil })
        let target = BackgroundTarget(app)
        let process = try XCTUnwrap(target.capturedProcessIdentity)
        let other: pid_t = process.pid + 1
        for source in ["next write", "posted activation check", "post receipt"] {
            let file = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
            defer { try? FileManager.default.removeItem(at: file) }
            var front = other
            let coordinator = SyntheticFocusCoordinator(
                workspaceNotifications: NotificationCenter(), foregroundPID: { front }, currentSession: { nil }
            ) { identity, existing in
                NativeSharedApplicationUse.join(identity, existingOnly: existing, testPath: file.path)
            }
            let use = NativeApplicationUse(scope: "turn", operation: source)
            try coordinator.begin(use)
            NativeApplicationUse.$current.withValue(use) { coordinator.retainUse(process) }
            let peer = try XCTUnwrap(NativeSharedApplicationUse.join(process, existingOnly: true, testPath: file.path))
            let old = try XCTUnwrap(peer.cleanupEpoch)
            peer.update(.init(epoch: old, window: 71, observed: true))
            func observeTarget() {
                NativeApplicationUse.$current.withValue(use) {
                    switch source {
                    case "next write": coordinator.willAct(process, intent: "click")
                    case "posted activation check": _ = coordinator.currentActivationPost(target)
                    default:
                        coordinator.recordLocalActivationPosted(target, process: process, form: .process,
                                                                during: coordinator.submissionEpoch(process))
                    }
                }
            }
            observeTarget()
            XCTAssertTrue(coordinator.watchesOwnedRow(process), source)
            front = process.pid
            observeTarget()
            front = other
            // A later write or a peer's late receipt must not revive the old right.
            NativeApplicationUse.$current.withValue(use) { coordinator.willAct(process, intent: "click") }
            peer.update(.init(epoch: old, window: 71, observed: true))
            XCTAssertFalse(peer.allowsCleanup(for: old), source)
            XCTAssertFalse(coordinator.watchesOwnedRow(process), source)
            let fresh = try XCTUnwrap(peer.cleanupEpoch)
            XCTAssertNotEqual(fresh, old, source)
            peer.update(.init(epoch: fresh, window: 71, observed: true))
            XCTAssertTrue(coordinator.watchesOwnedRow(process), source)
            peer.update(.init(epoch: old, window: 71, observed: true,
                              row: .init(window: 71, x: 10, y: 12),
                              rowWitness: .init(holderID: peer.holderID, address: .index(1))))
            XCTAssertEqual(peer.retire(), .peer)
            coordinator.finish(use)
            let last = await coordinator.end(use.scope)
            XCTAssertEqual(last["deactivationsPosted"] as? Int, 0, source)
            XCTAssertEqual(last["cleanupSkipped"] as? [String], ["cleanupRightLost"], source)
            await coordinator.stop()
        }
    }

    func testSessionSwitchBeforeAnyAXObservationRejectsNewDirectedWrites() async throws {
        let center = NotificationCenter()
        let coordinator = SyntheticFocusCoordinator(workspaceNotifications: center, currentSession: { nil })
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        func operation() -> NativeOperation {
            NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:], release: {}, cancelActive: {})
        }
        let original = operation()
        let waiting = try coordinator.admissionEpoch("turn")
        try original.beginActivity("turn", since: waiting, using: coordinator)
        center.post(name: NSWorkspace.sessionDidResignActiveNotification, object: nil)
        XCTAssertThrowsError(try coordinator.begin(.init(scope: "turn", operation: "while away"))) {
            XCTAssertEqual(($0 as? DriverError)?.code, .desktopUnavailable)
        }
        center.post(name: NSWorkspace.sessionDidBecomeActiveNotification, object: nil)
        XCTAssertThrowsError(try coordinator.begin(.init(scope: "turn", operation: "waited for desktop"), since: waiting)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .desktopUnavailable)
        }
        var units = 0
        func dispatch() -> [String: Any] {
            units += 1
            return ["dispatch": "dispatched", "cleanup": "complete"]
        }
        do {
            _ = try await original.execute(step: 1, payload: Data(), body: dispatch)
            XCTFail("The old operation started a unit after session return")
        } catch { XCTAssertEqual((error as? DriverError)?.code, .desktopUnavailable) }
        XCTAssertEqual(units, 0)
        let next = operation()
        try next.beginActivity("turn", since: coordinator.admissionEpoch("turn"), using: coordinator)
        _ = try await next.execute(step: 1, payload: Data(), body: dispatch)
        XCTAssertEqual(units, 1)
        for op in [original, next] {
            coordinator.finish(try XCTUnwrap(op.activityUse))
            _ = op.finish()
        }
        await coordinator.stop()
    }

    func testWorkspaceInterruptionRevokesSharedCleanupAndLateReceipts() async throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let target = BackgroundTarget(.current)
        let window = WindowGeometry.WindowMapping(id: 73, pid: process.pid, frame: .zero, title: nil, width: 0, height: 0)
        for (lost, resumed) in [(NSWorkspace.willSleepNotification, NSWorkspace.didWakeNotification),
                                (NSWorkspace.sessionDidResignActiveNotification, NSWorkspace.sessionDidBecomeActiveNotification)] {
            let center = NotificationCenter()
            let file = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
            defer { try? FileManager.default.removeItem(at: file) }
            let coordinator = SyntheticFocusCoordinator(workspaceNotifications: center, currentSession: { nil }) { process, existing in
                NativeSharedApplicationUse.join(process, existingOnly: existing, testPath: file.path)
            }
            let old = NativeApplicationUse(scope: UUID().uuidString, operation: "old")
            try coordinator.begin(old)
            NativeApplicationUse.$current.withValue(old) {
                coordinator.retainUse(process)
                coordinator.awaitTitleActivation(process: process, window: window.id)
            }
            let peer = try XCTUnwrap(NativeSharedApplicationUse.join(process, existingOnly: true, testPath: file.path))
            let before = try XCTUnwrap(peer.cleanupEpoch)
            XCTAssertTrue(coordinator.isAwaitingTitleActivation(process: process, foreground: false, window: window.id))
            center.post(name: lost, object: nil)
            XCTAssertFalse(peer.allowsCleanup(for: before), lost.rawValue)
            XCTAssertFalse(coordinator.isAwaitingTitleActivation(process: process, foreground: false, window: window.id))
            center.post(name: resumed, object: nil)
            NativeApplicationUse.$current.withValue(old) {
                coordinator.awaitTitleActivation(process: process, window: window.id)
                XCTAssertFalse(coordinator.isAwaitingTitleActivation(process: process, foreground: false, window: window.id))
            }
            let fresh = NativeApplicationUse(scope: old.scope, operation: "new")
            try coordinator.begin(fresh)
            let nextWindow: CGWindowID = 74
            NativeApplicationUse.$current.withValue(fresh) {
                coordinator.retainUse(process)
                coordinator.awaitTitleActivation(process: process, window: nextWindow)
            }
            // A confirmation returning late from the old window must not replace the new one.
            try NativeApplicationUse.$current.withValue(old) {
                try coordinator.remember(target, window: window, needsKeyWindow: true)
            }
            XCTAssertTrue(coordinator.isAwaitingTitleActivation(process: process, foreground: false, window: nextWindow))
            coordinator.finish(fresh)
            let ending = await coordinator.end(old.scope)
            XCTAssertEqual(ending["pending"] as? Bool, true)
            coordinator.finish(old)
            XCTAssertFalse(peer.allowsCleanup(for: before))
            await coordinator.stop()
            XCTAssertEqual(peer.retire(), .last)
        }
    }

    func testWakeWhileSessionIsAwayCannotReestablishWindowPreparation() async throws {
        let center = NotificationCenter()
        let coordinator = SyntheticFocusCoordinator(workspaceNotifications: center, currentSession: { nil })
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        coordinator.observe(-1) // Install workspace observation without contacting an AX provider.
        center.post(name: NSWorkspace.sessionDidResignActiveNotification, object: nil)
        center.post(name: NSWorkspace.willSleepNotification, object: nil)
        center.post(name: NSWorkspace.didWakeNotification, object: nil)
        let interim = NativeApplicationUse(scope: "turn", operation: "during interruption")
        XCTAssertThrowsError(try coordinator.begin(interim)) { XCTAssertEqual(($0 as? DriverError)?.code, .desktopUnavailable) }
        center.post(name: NSWorkspace.sessionDidBecomeActiveNotification, object: nil)
        NativeApplicationUse.$current.withValue(interim) {
            coordinator.awaitTitleActivation(process: process, window: 72)
            XCTAssertFalse(coordinator.isAwaitingTitleActivation(process: process, foreground: false, window: 72))
        }
        let fresh = NativeApplicationUse(scope: interim.scope, operation: "after return")
        try coordinator.begin(fresh)
        NativeApplicationUse.$current.withValue(fresh) {
            coordinator.awaitTitleActivation(process: process, window: 73)
            XCTAssertTrue(coordinator.isAwaitingTitleActivation(process: process, foreground: false, window: 73))
        }
        coordinator.finish(fresh)
        await coordinator.stop()
    }

    func testInitialConsoleEvidenceAndMissingSessionInformation() async throws {
        for (session, away): ([String: Any]?, Bool) in [
            ([kCGSessionOnConsoleKey: false], true), ([kCGSessionOnConsoleKey: true], false),
            ([kCGSessionOnConsoleKey: NSNumber(value: Int32(0))], false), (nil, false)
        ] {
            let center = NotificationCenter()
            let coordinator = SyntheticFocusCoordinator(workspaceNotifications: center, currentSession: { session })
            let use = NativeApplicationUse(scope: "turn", operation: "first")
            if away {
                XCTAssertThrowsError(try coordinator.begin(use)) { XCTAssertEqual(($0 as? DriverError)?.code, .desktopUnavailable) }
                center.post(name: NSWorkspace.sessionDidBecomeActiveNotification, object: nil)
            }
            try coordinator.begin(use)
            coordinator.finish(use)
            await coordinator.stop()
        }
    }

    func testBackgroundLaunchWhileOffConsoleStillHonorsTheHostScope() async throws {
        let coordinator = SyntheticFocusCoordinator(workspaceNotifications: NotificationCenter(),
                                                    currentSession: { [kCGSessionOnConsoleKey: false] })
        XCTAssertThrowsError(try coordinator.begin(.init(scope: "turn", operation: "click")))
        let intent = try NativeIntent(["kind": "launch", "parameters": [:]], mode: "write")
        let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:], release: {}, cancelActive: {})
        let epoch = try coordinator.admissionEpoch("turn", for: intent)
        try op.beginActivity("turn", since: epoch, using: coordinator)
        let result = try await op.execute(step: 1, payload: Data()) { ["dispatch": "dispatched", "cleanup": "complete"] }
        XCTAssertEqual(result["dispatch"] as? String, "dispatched")
        let end = await coordinator.end("turn")
        XCTAssertEqual(end["pending"] as? Bool, true)
        XCTAssertThrowsError(try coordinator.admissionEpoch("turn", for: intent)) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
        coordinator.finish(try XCTUnwrap(op.activityUse))
        _ = op.finish()
        await coordinator.stop()
    }

    func testInterruptedDragFinishesItsReleaseAndPreservesItsReceiptAcrossSessionReturn() async throws {
        let center = NotificationCenter()
        let coordinator = SyntheticFocusCoordinator(workspaceNotifications: center, currentSession: { nil })
        let intent = try NativeIntent(["kind": "drag", "parameters": [:]], mode: "write")
        let old = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:], release: {}, cancelActive: {})
        try old.beginActivity("turn", since: coordinator.admissionEpoch("turn"), using: coordinator)
        let use = try XCTUnwrap(old.activityUse)
        let global = NativeOperation(timeoutMs: 3000, writable: true, intent: try NativeIntent([
            "kind": "drag", "parameters": [:], "globalInput": true], mode: "write"), target: [:], release: {}, cancelActive: {})
        defer { _ = old.finish(); _ = global.finish() }
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        let start = CGPoint(x: 10, y: 10), end = CGPoint(x: 45, y: 35)
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
            "fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y], foreground: false)
        let sequence = try NativePointerEvents(request: request, from: start, to: end, viewport: CGSize(width: 60, height: 60),
                                               source: Input.source(), windowID: 73, positionBeforeGesture: false)
        var posted: [CGEventType] = []
        do {
            try await sequence.deliver(check: { _, _ in try old.check(write: true) }, post: { event, _ in
                posted.append(event.type)
                if event.type == .leftMouseDown { center.post(name: NSWorkspace.sessionDidResignActiveNotification, object: nil) }
            }, canRelease: { true }, skipped: { XCTFail("Missing paired release") }, onDispatch: {
                try old.check(write: true)
                receipt.dispatch = "unknown"
                old.recordInputDispatch()
            }, onPosted: receipt.recordAccepted)
            XCTFail("Interrupted drag was allowed to continue")
        } catch { receipt.recordFailure(error) }
        XCTAssertEqual(posted, [.mouseMoved, .leftMouseDown, .leftMouseUp])
        XCTAssertEqual(receipt.errorCode, .desktopUnavailable)
        XCTAssertEqual(receipt.dispatch, "partial")
        XCTAssertEqual(receipt.acceptedCount, 1)
        XCTAssertEqual(receipt.cleanup, "complete")
        XCTAssertNoThrow(try old.check(), "The read suffix can still observe partial input")
        XCTAssertNoThrow(try global.check(write: true))
        center.post(name: NSWorkspace.sessionDidBecomeActiveNotification, object: nil)
        XCTAssertThrowsError(try old.check(write: true)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .desktopUnavailable)
            XCTAssertEqual(($0 as? DriverError)?.effect, .possible)
        }
        coordinator.finish(use)
        let fresh = NativeApplicationUse(scope: use.scope, operation: "after return")
        try coordinator.begin(fresh)
        XCTAssertNoThrow(try coordinator.checkWrite(fresh))
        coordinator.finish(fresh)
        await coordinator.stop()
    }

    func testEndCanWaitForAShortUnrelatedWriterWithoutHoldingTheDesktopBetweenCalls() async throws {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: file) }
        let active = try await DesktopLease.acquire(testPath: file.path)
        defer { active.release() }
        let finishing = Task { @MainActor in
            await DesktopLease.acquireForCleanup(until: ProcessInfo.processInfo.systemUptime + 1, testPath: file.path)
        }
        try await Task.sleep(for: .milliseconds(35))
        active.release()
        let completed = await finishing.value
        XCTAssertNotNil(completed)
        defer { completed?.release() }
        let expired = await DesktopLease.acquireForCleanup(until: ProcessInfo.processInfo.systemUptime, testPath: file.path)
        XCTAssertNil(expired)
    }
    func testHostCanBindAndEndScopeAcrossTwoWindowWrites() throws {
        let activity = UUID().uuidString
        for window in ["first", "second"] {
            let target: [String: Any] = ["session": "driver", "instance": "app", "rootWindow": window,
                                        "surface": "surface", "node": NSNull(), "capture": "image"]
            let begin: [String: Any] = ["mode": "write", "target": target, "activityScope": activity,
                                        "intent": ["kind": "click", "parameters": [:]] as [String: Any]]
            XCTAssertNoThrow(try NativeBeginRequest(begin))
        }
        XCTAssertNoThrow(try DriverPipeline.validate("endActivityScope"))
    }

    func testPublicContractModeOmitsBothSyntheticNotificationsAndDirectedPointerTransport() throws {
        let disabled = ProcessInfo.processInfo.environment["COMPUTER_USE_MACOS_BACKGROUND_COMPATIBILITY"] == "0"
        XCTAssertEqual(SyntheticFocusEvents.compatibilityEnabled, !disabled)
        if disabled {
            XCTAssertNil(SyntheticFocusEvents.applicationActivation(window: 10))
            XCTAssertNil(SyntheticFocusEvents.applicationDeactivation())
            XCTAssertThrowsError(try SyntheticFocusEvents.keyFocus())
            XCTAssertFalse(BackgroundEvents.capabilities.windowDirectedTransport)
        }
        XCTAssertNotNil(CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown, mouseCursorPosition: .zero, mouseButton: .left))
    }

    func testConstructibleFocusNotificationDoesNotDependOnKernelBuild() throws {
        guard SyntheticFocusEvents.compatibilityEnabled else { return }
        let event = try XCTUnwrap(CGEvent(source: nil))
        XCTAssertTrue(try SyntheticFocusEvents.keyFocus { event } === event)
    }

    // Run with COMPUTER_USE_MACOS_BACKGROUND_COMPATIBILITY=0 to exercise an unavailable notification route.
    func testConfirmingOwnedWindowDoesNotRequireSyntheticFocusNotifications() throws {
        _ = NSApplication.shared
        let frame = CGRect(x: 0, y: 0, width: 32, height: 32)
        let window = NSWindow(contentRect: frame, styleMask: .borderless, backing: .buffered, defer: false)
        let target = BackgroundTarget(.current)
        func confirm(_ pid: pid_t) throws {
            let mapping = WindowGeometry.WindowMapping(
                id: CGWindowID(window.windowNumber), pid: pid, frame: frame, title: nil, width: 32, height: 32)
            let request = NativeFocusRequest(target: target, window: mapping, element: nil, needsKeyWindow: false,
                                            check: {}, onPreparation: { _ in XCTFail("unexpected preparation") },
                                            onCleanupUnknown: {})
            try ConfirmFocusPreparationPass.run(request)
        }
        try confirm(getpid())
        XCTAssertFalse(window.isVisible)
        XCTAssertThrowsError(try confirm(-1)) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
    }

    func testUnavailableKeyFocusRecordsNoPreparationAndPostsNothing() {
        var progress: [String] = []
        XCTAssertThrowsError(try PrepareSyntheticApplicationPass.send(
            window: 73, make: { try SyntheticFocusEvents.keyFocus { nil } }, beforeSend: {},
            onPreparation: { progress.append($0) }, onNativePreparation: { _ in progress.append("native") },
            post: { _ in progress.append("post") }, afterSend: {})) { XCTAssertTrue($0 is NativePreparationUnavailable) }
        XCTAssertTrue(progress.isEmpty)
    }

    func testDesktopAvailabilityUsesWindowServerSession() throws {
        let live: [String: Any] = [kCGSessionLoginDoneKey: true, kCGSessionOnConsoleKey: true]
        XCTAssertNoThrow(try BackgroundTarget.validateSession(live, input: true))
        var locked = live
        locked["CGSSessionScreenIsLocked"] = true
        XCTAssertThrowsError(try BackgroundTarget.validateSession(locked, input: true))
        XCTAssertThrowsError(try BackgroundTarget.validateSession(nil, input: true))
        XCTAssertNoThrow(try BackgroundTarget.validateSession([:], input: true))
        let offConsole: [String: Any] = [kCGSessionOnConsoleKey: false]
        XCTAssertThrowsError(try BackgroundTarget.validateSession(offConsole, input: true))
        XCTAssertNoThrow(try BackgroundTarget.validateSession(offConsole, input: false))
    }

    func testKnownActiveWindowCanPrepareWithoutConsultingKeyFocusCompatibility() async throws {
        let target = BackgroundTarget(.current)
        let window = WindowGeometry.WindowMapping(
            id: 87, pid: target.application.processIdentifier, frame: .zero, title: nil, width: 0, height: 0)
        let request = NativeFocusRequest(target: target, window: window, element: nil, needsKeyWindow: true,
                                         check: {}, onPreparation: { _ in }, onCleanupUnknown: {})
        var stages: [String] = []
        _ = try await NativeFocusPipeline.run(request, observeOutcome: false, stages: .init(
            begin: { _ in }, applicationContext: { _ in },
            sample: { _ in .init(foreground: false, reportedActive: true, focusedWindow: 86, prepared: false) },
            notify: { _ in
                _ = try SyntheticFocusEvents.keyFocus { XCTFail("unneeded focus notification"); return nil }
            },
            selectWindow: { _ in stages.append("window") }, settle: { _ in }, confirm: { _ in stages.append("confirm") }))
        XCTAssertEqual(stages, ["window", "confirm"])
    }

    func testSharedUseWaitsForBothOwnersAndTheLastGestureThenRejectsLateNewWrites() throws {
        var owners = NativeApplicationUseOwners()
        let a = NativeApplicationUse(scope: "A", operation: "open")
        let b = NativeApplicationUse(scope: "B", operation: "select")
        let original = NativeProcessIdentity(pid: 42, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        let other = NativeProcessIdentity(pid: 43, parent: 1, seconds: 1, microseconds: 0, executable: "/fixtureB")
        owners.begin(a)
        owners.use(original, by: a)
        owners.use(other, by: a)
        XCTAssertTrue(owners.finish(a).isEmpty)
        owners.begin(b)
        owners.use(original, by: b)
        let firstEnd = owners.end("A")
        XCTAssertEqual(firstEnd.released, [other])
        XCTAssertFalse(firstEnd.pending)
        XCTAssertTrue(owners.isHeld(original))
        XCTAssertTrue(owners.end("B").pending)
        XCTAssertThrowsError(try owners.checkAdmission("B"))
        XCTAssertEqual(owners.finish(b), [original])
        XCTAssertFalse(owners.isHeld(original))
        XCTAssertTrue(owners.end("B").released.isEmpty)
        XCTAssertTrue(owners.finish(b).isEmpty)
    }

    func testRevocationDropsHoldersButStillWaitsForTheInterruptedGesture() throws {
        var owners = NativeApplicationUseOwners()
        let process = NativeProcessIdentity(pid: 42, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        let old = NativeApplicationUse(scope: "same turn", operation: "old gesture")
        owners.begin(old)
        owners.use(process, by: old)
        owners.invalidateObservation()
        XCTAssertFalse(owners.isHeld(process))
        owners.use(process, by: old)
        XCTAssertFalse(owners.isHeld(process), "a suspended pre-revocation operation reattached the old use")
        let new = NativeApplicationUse(scope: old.scope, operation: "after resumption")
        try owners.checkAdmission(new.scope)
        owners.begin(new)
        owners.use(process, by: new)
        XCTAssertTrue(owners.isHeld(process))
        XCTAssertTrue(owners.finish(new).isEmpty)
        XCTAssertTrue(owners.end(old.scope).pending, "the original operation still owes its paired release")
        XCTAssertEqual(owners.finish(old), [process])
        XCTAssertFalse(owners.end(old.scope).pending)
    }
}
