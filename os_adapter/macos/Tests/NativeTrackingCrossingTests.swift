// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class NativeTrackingCrossingTests: XCTestCase {
    @MainActor func testSameProcessWatchingNineWindowsRetainsTheFirstCrossing() throws {
        let owner = NativeProcessIdentity(pid: 711, parent: 1, seconds: 5, microseconds: 0, executable: "/owned")
        let original: CGWindowID = 413
        var installs = [pid_t]()
        var receive: NativeWindowTrackingRegion.Receive?
        let observer = NativeWindowTrackingRegion(services: .init(
            installTap: { pid, callback in
                installs.append(pid)
                receive = callback
                return .init(isEnabled: { true }, invalidate: {})
            }, pointerLocation: { nil }))
        observer.observe(owner, window: original)
        for type: NSEvent.EventType in [.mouseEntered, .mouseExited] {
            let event = try XCTUnwrap(NSEvent.enterExitEvent(with: type, location: .zero, modifierFlags: [],
                timestamp: 0, windowNumber: Int(original), context: nil, eventNumber: 0, trackingNumber: 61,
                userData: nil)?.cgEvent)
            event.setIntegerValueField(.eventSourceUnixProcessID, value: 0)
            event.setIntegerValueField(.eventTargetUnixProcessID, value: Int64(owner.pid))
            receive?(event.type, event)
        }
        XCTAssertEqual(observer.observedRegion(owner, window: original), 61)
        for window in (original + 1)...(original + 8) {
            observer.observe(owner, window: window)
        }
        XCTAssertEqual(observer.observedRegion(owner, window: original), 61)
        XCTAssertEqual(installs, [owner.pid])
    }

    @MainActor func testOptionalDragPreparationChecksDeadlineBeforeAndAfterLiveValidation() {
        let deadline = 10.0
        for (start, end, expectedChecks, expectedResult) in [
            (10.0, 10.0, 0, false),
            (9.0, 10.0, 1, false),
            (9.0, 9.5, 1, true),
        ] {
            var uptime = start
            var checks = 0
            let qualified = NativeWindowTrackingRegion.validateDragPreparation(
                until: deadline, uptime: { uptime }, check: {
                    checks += 1
                    uptime = end
                    return true
                })
            XCTAssertEqual(checks, expectedChecks)
            XCTAssertEqual(qualified, expectedResult)
        }
    }

    @MainActor private final class TrackingFixture {
        final class Probe {
            let pid: pid_t
            let receive: NativeWindowTrackingRegion.Receive
            var enabled = true
            var invalidated = false

            init(pid: pid_t, receive: @escaping NativeWindowTrackingRegion.Receive) {
                self.pid = pid
                self.receive = receive
            }
        }

        var probes = [Probe]()
        var owners: [CGWindowID: pid_t]?
        var catalogueReads = 0
        var canInstall = true
        var pointerSamples = 0
        var pointer = CGPoint(x: -816, y: 320)
        var hit: NativeInputWindowHit.WindowServer = .unavailable

        lazy var observer = NativeWindowTrackingRegion(services: .init(
            installTap: { [weak self] pid, receive in
                guard let self, canInstall else { return nil }
                let probe = Probe(pid: pid, receive: receive)
                probes.append(probe)
                return .init(isEnabled: { probe.enabled && !probe.invalidated }, invalidate: { probe.invalidated = true })
            }, pointerLocation: { [weak self] in
                guard let self else { return nil }
                pointerSamples += 1
                return pointer
            }, windowOwners: { [weak self] in
                guard let self else { return nil }
                catalogueReads += 1
                return owners
            }, stationaryHit: { [weak self] point in
                guard let self, point == pointer else { return .unavailable }
                return hit
            }))

        func crossing(_ type: NSEvent.EventType, _ probe: Probe, window: CGWindowID, tag: Int,
                      source: pid_t = 0, target: pid_t? = nil) throws {
            let event = try XCTUnwrap(NSEvent.enterExitEvent(with: type, location: .zero, modifierFlags: [],
                timestamp: 0, windowNumber: Int(window), context: nil, eventNumber: 0, trackingNumber: tag,
                userData: nil)?.cgEvent)
            event.location = pointer
            event.timestamp = DispatchTime.now().uptimeNanoseconds
            event.setIntegerValueField(.eventSourceUnixProcessID, value: Int64(source))
            event.setIntegerValueField(.eventTargetUnixProcessID, value: Int64(target ?? probe.pid))
            probe.receive(event.type, event)
        }

        func pair(_ probe: Probe, window: CGWindowID, tag: Int, source: pid_t = 0, target: pid_t? = nil) throws {
            try crossing(.mouseEntered, probe, window: window, tag: tag, source: source, target: target)
            try crossing(.mouseExited, probe, window: window, tag: tag, source: source, target: target)
        }
    }

    private func owner(_ pid: pid_t, birth: UInt64 = 5) -> NativeProcessIdentity {
        .init(pid: pid, parent: 1, seconds: birth, microseconds: 0, executable: "/owned")
    }

    @MainActor func testWindowAddressedWhileTapUnavailableReceivesCrossingsAfterReattach() throws {
        let fixture = TrackingFixture()
        let process = owner(711)
        let first: CGWindowID = 413, second: CGWindowID = 414
        fixture.observer.observe(process, window: first)
        let old = try XCTUnwrap(fixture.probes.last)
        old.enabled = false
        fixture.canInstall = false
        fixture.observer.observe(process, window: second)
        XCTAssertTrue(old.invalidated)
        fixture.canInstall = true
        fixture.observer.observe(process, window: first)
        let new = try XCTUnwrap(fixture.probes.last)
        try fixture.pair(new, window: second, tag: 62)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: second), 62)
    }

    @MainActor func testReattachSamplesInitiallyHitSiblingForItsFirstStationaryExit() throws {
        let fixture = TrackingFixture()
        let process = owner(711)
        let first: CGWindowID = 413, sibling: CGWindowID = 414
        fixture.observer.observe(process, window: first)
        fixture.observer.observe(process, window: sibling)
        let old = try XCTUnwrap(fixture.probes.last)
        old.enabled = false
        fixture.hit = .window(sibling)
        fixture.observer.observe(process, window: first)
        let new = try XCTUnwrap(fixture.probes.last)
        XCTAssertEqual(fixture.pointerSamples, 3)
        fixture.hit = .window(501)
        try fixture.crossing(.mouseExited, new, window: first, tag: 61)
        try fixture.crossing(.mouseExited, new, window: sibling, tag: 62)
        XCTAssertNil(fixture.observer.observedRegion(process, window: first))
        XCTAssertEqual(fixture.observer.observedRegion(process, window: sibling), 62)
    }

    @MainActor func testFirstSystemExitUsesTheCurrentHitAtTheMovedPointer() throws {
        let fixture = TrackingFixture()
        let process = owner(711)
        let target: CGWindowID = 22577, destination: CGWindowID = 22578
        fixture.pointer = CGPoint(x: 237, y: 226)
        fixture.hit = .window(target)
        fixture.observer.observe(process, window: target)
        let probe = try XCTUnwrap(fixture.probes.last)

        fixture.pointer = CGPoint(x: 363, y: 226)
        fixture.hit = .window(destination)
        try fixture.crossing(.mouseExited, probe, window: target, tag: 1_646_665)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: target), 1_646_665)
    }

    @MainActor func testTrackingDragAllowsConfirmedEmptyPhysicalPointerButRequiresEvidence() {
        let target: CGWindowID = 413, other: CGWindowID = 414
        func allows(_ hit: NativeInputWindowHit) -> Bool {
            NativeWindowTrackingRegion.canPrepareDragAwayFromPhysicalPointer(target, startHit: other, physicalHit: hit)
        }
        XCTAssertTrue(allows(.init(windowServer: .noWindow, accessibility: nil)))
        XCTAssertTrue(allows(.init(windowServer: .window(other), accessibility: nil)))
        XCTAssertTrue(allows(.init(windowServer: .failed(-1), accessibility: .window(other))))
        XCTAssertFalse(allows(.init(windowServer: .window(target), accessibility: nil)))
        XCTAssertFalse(allows(.init(windowServer: .unavailable, accessibility: .window(target))))
        XCTAssertFalse(allows(.init(windowServer: .unavailable, accessibility: .noElement)))
        XCTAssertFalse(allows(.init(windowServer: .failed(-1), accessibility: .unresolvedWindow)))
    }

    @MainActor func testTrackingDragCanStartInExposedWindowWhilePhysicalPointerIsElsewhere() {
        let target: CGWindowID = 413, other: CGWindowID = 414
        let allows = NativeWindowTrackingRegion.canPrepareDragAwayFromPhysicalPointer
        let elsewhere = NativeInputWindowHit(windowServer: .window(other), accessibility: nil)
        let inside = NativeInputWindowHit(windowServer: .window(target), accessibility: nil)
        XCTAssertTrue(allows(target, target, elsewhere))
        XCTAssertTrue(allows(target, other, elsewhere))
        XCTAssertFalse(allows(target, target, inside))
        XCTAssertFalse(allows(target, nil, elsewhere))
    }

    @MainActor func testTrackedDragExitUsesConfirmedCurrentPhysicalSeparation() {
        let target: CGWindowID = 413, other: CGWindowID = 414
        let current = CGPoint(x: 410, y: 420)
        func allows(_ hit: NativeInputWindowHit) -> Bool {
            NativeWindowTrackingRegion.canFinishDragAwayFromPhysicalPointer(
                target, livePointer: current, hitAt: { point in
                    XCTAssertEqual(point, current)
                    return hit
                })
        }
        XCTAssertTrue(allows(.init(windowServer: .noWindow, accessibility: nil)))
        XCTAssertTrue(allows(.init(windowServer: .window(other), accessibility: nil)))
        XCTAssertTrue(allows(.init(windowServer: .failed(-1), accessibility: .window(other))))
        XCTAssertFalse(allows(.init(windowServer: .window(target), accessibility: nil)))
        XCTAssertFalse(allows(.init(windowServer: .unavailable, accessibility: .window(target))))
        XCTAssertFalse(allows(.init(windowServer: .unavailable, accessibility: .noElement)))
        XCTAssertFalse(allows(.init(windowServer: .failed(-1), accessibility: .unresolvedWindow)))
        XCTAssertFalse(NativeWindowTrackingRegion.canFinishDragAwayFromPhysicalPointer(
            target, livePointer: nil, hitAt: { _ in
                XCTFail("cleanup must not look up the pre-drag cursor in place of the current one")
                return .init(windowServer: .window(other), accessibility: nil)
            }))
    }

    @MainActor func testFirstNaturalExitToConfirmedEmptyPointLearnsOriginalWindowRegion() throws {
        let fixture = TrackingFixture()
        let process = owner(711)
        let original: CGWindowID = 413
        fixture.hit = .window(original)
        fixture.observer.observe(process, window: original)
        let tap = try XCTUnwrap(fixture.probes.first)
        fixture.hit = .noWindow
        try fixture.crossing(.mouseExited, tap, window: original, tag: 61, source: getpid())
        try fixture.crossing(.mouseExited, tap, window: original + 1, tag: 62)
        XCTAssertNil(fixture.observer.observedRegion(process, window: original))
        try fixture.crossing(.mouseExited, tap, window: original, tag: 63)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: original), 63)
    }

    @MainActor func testRegisteringNewSiblingOnLiveTapPreservesEarlierCrossingUnderPointer() throws {
        let fixture = TrackingFixture()
        let process = owner(711)
        let original: CGWindowID = 413
        fixture.observer.observe(process, window: original)
        let tap = try XCTUnwrap(fixture.probes.first)
        try fixture.pair(tap, window: original, tag: 61)
        fixture.hit = .window(original)
        fixture.observer.observe(process, window: original + 1)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: original), 61)
        XCTAssertEqual(fixture.pointerSamples, 2)
    }

    @MainActor func testPendingFirstAttachmentRetainsItsWindowWithoutDisplacingLiveProcesses() throws {
        let fixture = TrackingFixture()
        let first = owner(711), pending = owner(712)
        fixture.observer.observe(first, window: 413)
        let firstTap = try XCTUnwrap(fixture.probes.first)
        try fixture.pair(firstTap, window: 413, tag: 61)
        fixture.canInstall = false
        fixture.observer.observe(pending, window: 414)
        XCTAssertEqual(fixture.pointerSamples, 1)
        fixture.canInstall = true
        fixture.observer.observe(pending, window: 415)
        let revived = try XCTUnwrap(fixture.probes.last)
        try fixture.pair(revived, window: 414, tag: 62)
        XCTAssertEqual(fixture.observer.observedRegion(pending, window: 414), 62)
        for pid: pid_t in 713...718 { fixture.observer.observe(owner(pid), window: CGWindowID(pid)) }
        fixture.canInstall = false
        fixture.observer.observe(owner(719), window: 719)
        XCTAssertEqual(fixture.probes.count, 8)
        XCTAssertTrue(fixture.probes.allSatisfy { !$0.invalidated })
        XCTAssertEqual(fixture.observer.observedRegion(first, window: 413), 61)
        revived.enabled = false
        fixture.canInstall = true
        fixture.observer.observe(owner(719), window: 719)
        XCTAssertTrue(revived.invalidated)
        XCTAssertFalse(firstTap.invalidated)
        XCTAssertEqual(fixture.observer.observedRegion(first, window: 413), 61)
    }

    @MainActor func testSharedTapOnlyRecordsKnownWindowsAndRetiresConflictingOwners() throws {
        let fixture = TrackingFixture()
        let first = owner(711), other = owner(712)
        let original: CGWindowID = 413, sibling: CGWindowID = 414
        fixture.observer.observe(first, window: original)
        let firstTap = try XCTUnwrap(fixture.probes.last)
        try fixture.pair(firstTap, window: sibling, tag: 62)
        fixture.observer.observe(first, window: sibling)
        XCTAssertNil(fixture.observer.observedRegion(first, window: sibling))
        try fixture.pair(firstTap, window: original, tag: 61)
        try fixture.pair(firstTap, window: sibling, tag: 62)
        try fixture.pair(firstTap, window: original, tag: 99, source: getpid())
        try fixture.pair(firstTap, window: original, tag: 99, target: other.pid)
        XCTAssertEqual(fixture.observer.observedRegion(first, window: original), 61)
        XCTAssertEqual(fixture.observer.observedRegion(first, window: sibling), 62)
        fixture.observer.observe(other, window: original)
        let otherTap = try XCTUnwrap(fixture.probes.last)
        try fixture.pair(firstTap, window: original, tag: 63)
        XCTAssertNil(fixture.observer.observedRegion(first, window: original))
        XCTAssertNil(fixture.observer.observedRegion(other, window: original))
        try fixture.pair(otherTap, window: original, tag: 64)
        XCTAssertEqual(fixture.observer.observedRegion(other, window: original), 64)
        XCTAssertEqual(fixture.observer.observedRegion(first, window: sibling), 62)
        XCTAssertEqual(fixture.catalogueReads, 0)
    }

    @MainActor func testDisabledTapDiscardsAllCrossingsAndRebuildsExistingWindowAddresses() throws {
        let fixture = TrackingFixture()
        let process = owner(711)
        let first: CGWindowID = 413, second: CGWindowID = 414
        fixture.observer.observe(process, window: first)
        fixture.observer.observe(process, window: second)
        let initialTap = try XCTUnwrap(fixture.probes.first)
        try fixture.pair(initialTap, window: first, tag: 61)
        try fixture.pair(initialTap, window: second, tag: 62)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: first), 61)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: second), 62)
        initialTap.receive(.tapDisabledByTimeout, try XCTUnwrap(CGEvent(source: nil)))
        XCTAssertNil(fixture.observer.observedRegion(process, window: first))
        XCTAssertNil(fixture.observer.observedRegion(process, window: second))
        initialTap.enabled = false
        fixture.canInstall = false
        fixture.observer.observe(process, window: first)
        XCTAssertTrue(initialTap.invalidated)
        XCTAssertEqual(fixture.probes.count, 1)
        fixture.canInstall = true
        fixture.observer.observe(process, window: first)
        let replacement = try XCTUnwrap(fixture.probes.last)
        XCTAssertTrue(initialTap.invalidated)
        XCTAssertEqual(fixture.probes.count, 2)
        XCTAssertEqual(fixture.pointerSamples, 3)
        try fixture.pair(initialTap, window: second, tag: 63)
        XCTAssertNil(fixture.observer.observedRegion(process, window: second))
        try fixture.pair(replacement, window: second, tag: 64)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: second), 64)
        fixture.observer.stop()
        XCTAssertTrue(replacement.invalidated)
        XCTAssertNil(fixture.observer.observedRegion(process, window: second))
        fixture.observer.observe(process, window: second)
        let reopened = try XCTUnwrap(fixture.probes.last)
        try fixture.pair(replacement, window: second, tag: 65)
        XCTAssertNil(fixture.observer.observedRegion(process, window: second))
        try fixture.pair(reopened, window: second, tag: 66)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: second), 66)
    }

    @MainActor func testProcessLimitAndPIDReuseKeepOtherIncarnationsSeparate() throws {
        let fixture = TrackingFixture()
        let process = owner(711)
        let original: CGWindowID = 413, sibling: CGWindowID = 414
        fixture.observer.observe(process, window: original)
        fixture.observer.observe(process, window: sibling)
        let initialTap = try XCTUnwrap(fixture.probes.first)
        try fixture.pair(initialTap, window: original, tag: 61)
        try fixture.pair(initialTap, window: sibling, tag: 62)
        let renewed = owner(process.pid, birth: 6)
        fixture.observer.observe(renewed, window: original)
        let renewedTap = try XCTUnwrap(fixture.probes.last)
        XCTAssertTrue(initialTap.invalidated)
        XCTAssertNil(fixture.observer.observedRegion(process, window: sibling))
        try fixture.pair(renewedTap, window: sibling, tag: 63)
        XCTAssertNil(fixture.observer.observedRegion(renewed, window: sibling))
        try fixture.pair(renewedTap, window: original, tag: 64)
        for pid in 712...718 {
            fixture.observer.observe(owner(pid_t(pid)), window: CGWindowID(pid))
        }
        XCTAssertEqual(fixture.observer.observedRegion(renewed, window: original), 64)
        fixture.observer.observe(owner(719), window: 719)
        XCTAssertTrue(renewedTap.invalidated)
        XCTAssertNil(fixture.observer.observedRegion(renewed, window: original))
        XCTAssertFalse(try XCTUnwrap(fixture.probes.last).invalidated)
        XCTAssertEqual(fixture.catalogueReads, 0)
    }

    @MainActor func testDocumentCapacityRetiresOnlyProvenEndedOrReassignedWindows() throws {
        let fixture = TrackingFixture()
        let process = owner(711)
        let first: CGWindowID = 1, otherOwner: CGWindowID = 2, survivor: CGWindowID = 512, next: CGWindowID = 513
        for id in first...survivor { fixture.observer.observe(process, window: id) }
        XCTAssertEqual(fixture.probes.count, 1)
        XCTAssertEqual(fixture.catalogueReads, 0)
        let tap = try XCTUnwrap(fixture.probes.first)
        try fixture.pair(tap, window: first, tag: 61)
        try fixture.pair(tap, window: otherOwner, tag: 62)
        try fixture.pair(tap, window: survivor, tag: 63)
        fixture.observer.observe(process, window: next)
        try fixture.pair(tap, window: next, tag: 64)
        XCTAssertEqual(fixture.catalogueReads, 1)
        XCTAssertNil(fixture.observer.observedRegion(process, window: next))
        XCTAssertEqual(fixture.observer.observedRegion(process, window: first), 61)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: otherOwner), 62)
        fixture.owners = Dictionary(uniqueKeysWithValues: (otherOwner...next).map { ($0, process.pid) })
        fixture.owners?[otherOwner] = process.pid + 1
        fixture.observer.observe(process, window: next)
        try fixture.pair(tap, window: first, tag: 65)
        try fixture.pair(tap, window: otherOwner, tag: 66)
        try fixture.pair(tap, window: next, tag: 67)
        XCTAssertEqual(fixture.catalogueReads, 2)
        XCTAssertNil(fixture.observer.observedRegion(process, window: first))
        XCTAssertNil(fixture.observer.observedRegion(process, window: otherOwner))
        XCTAssertEqual(fixture.observer.observedRegion(process, window: survivor), 63)
        XCTAssertEqual(fixture.observer.observedRegion(process, window: next), 67)
    }

    @MainActor func testDirectedPacketsAndForeignWindowsCannotSupplyATrackingRegion() throws {
        var crossing = NativeTrackingCrossing()
        let window: CGWindowID = 413, pid: pid_t = 711
        func pair(_ windowID: CGWindowID, _ owner: pid_t, number: Int, addressed: Bool = false) throws {
            for type: NSEvent.EventType in [.mouseEntered, .mouseExited] {
                let event = try XCTUnwrap(NSEvent.enterExitEvent(with: type, location: .zero, modifierFlags: [],
                    timestamp: 0, windowNumber: Int(windowID), context: nil, eventNumber: 0,
                    trackingNumber: number, userData: nil)?.cgEvent)
                event.setIntegerValueField(.eventTargetUnixProcessID, value: Int64(owner))
                event.setIntegerValueField(.eventSourceUnixProcessID, value: addressed ? Int64(getpid()) : 0)
                crossing.record(event.type, event, pid: pid, window: window)
            }
        }
        try pair(window + 1, pid, number: 5)
        try pair(window, pid + 1, number: 5)
        try pair(window, pid, number: 5, addressed: true)
        XCTAssertNil(crossing.region)
        try pair(window, pid, number: 7)
        XCTAssertEqual(crossing.region, 7)
        try pair(window, pid, number: 9, addressed: true)
        XCTAssertEqual(crossing.region, 7)
        let event = try XCTUnwrap(CGEvent(source: nil))
        crossing.record(.tapDisabledByTimeout, event, pid: pid, window: window)
        XCTAssertNil(crossing.region)
    }

    @MainActor func testNodeObservationRegistersOnlyItsRetainedPhysicalWindow() throws {
        let state = NativeDesktopState()
        let execution = NativeExecution(state: state, session: "tree", cancelActive: {}, cancelForSharingStop: {})
        var registrations = [CGWindowID]()
        let scopes = NativeScopeResolver(
            session: "tree", applications: state.applications, appSelections: state.appSelections,
            sharing: state.sharing, desktop: { state.desktop }, directory: execution.directory, captures: execution.captures,
            pointer: state.pointer, observeReadTracking: { registrations.append($0.mapping.id) })
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let mapping = WindowGeometry.WindowMapping(id: 37, pid: process.pid, frame: .zero, title: nil, width: 0, height: 0)
        let window = NativeWindows.Window(application: .current, process: process, mapping: mapping, onScreen: true)
        var binding = execution.directory.retainDesktopWindow(window, owner: .current)
        // Capture already observes the physical mapping proved during pixel delivery.
        scopes.observePointer(binding)
        scopes.observePointer(["node": "n1", "surface": "unknown"])
        XCTAssertTrue(registrations.isEmpty)
        binding["node"] = "n1"
        scopes.observePointer(binding)
        XCTAssertEqual(registrations, [37])
    }

    @MainActor func testFirstSystemExitOfTheInitiallyHitWindowCanIdentifyItsRegion() throws {
        let point = CGPoint(x: 20, y: 40), window: CGWindowID = 210, pid: pid_t = 410
        func exit(_ crossing: inout NativeTrackingCrossing, hit: NativeInputWindowHit.WindowServer, time: CGEventTimestamp = 21,
                  currentPoint: CGPoint? = nil, source: pid_t = 0) throws {
            let event = try XCTUnwrap(NSEvent.enterExitEvent(with: .mouseExited, location: .zero, modifierFlags: [],
                timestamp: 0, windowNumber: Int(window), context: nil, eventNumber: 0, trackingNumber: 51, userData: nil)?.cgEvent)
            event.location = point
            event.timestamp = time
            event.setIntegerValueField(.eventTargetUnixProcessID, value: Int64(pid))
            event.setIntegerValueField(.eventSourceUnixProcessID, value: Int64(source))
            crossing.record(event.type, event, pid: pid, window: window, currentHit: { sampledPoint in
                sampledPoint == (currentPoint ?? point) ? hit : .unavailable
            })
        }
        let initial = NativeTrackingCrossing(initialHitTime: 20)
        var valid = initial
        try exit(&valid, hit: .window(211), source: getpid())
        XCTAssertNil(valid.region)
        try exit(&valid, hit: .window(211))
        XCTAssertEqual(valid.region, 51)
        var noInitialHit = NativeTrackingCrossing()
        try exit(&noInitialHit, hit: .window(211))
        XCTAssertNil(noInitialHit.region)
        for hit: NativeInputWindowHit.WindowServer in [.window(window), .unavailable, .failed(-1)] {
            var unconfirmed = initial
            try exit(&unconfirmed, hit: hit)
            XCTAssertNil(unconfirmed.region)
            try exit(&unconfirmed, hit: .window(211))
            XCTAssertNil(unconfirmed.region)
        }
        var early = initial
        try exit(&early, hit: .window(211), time: 19)
        XCTAssertNil(early.region)
        var displaced = initial
        try exit(&displaced, hit: .window(211), currentPoint: CGPoint(x: 60, y: 70))
        XCTAssertNil(displaced.region)
        var mismatched = initial
        mismatched.observe(entering: true, number: 77)
        try exit(&mismatched, hit: .window(211))
        XCTAssertNil(mismatched.region)
    }

    @MainActor func testQueuedCrossingBeforeInitialHitDoesNotConsumeTheFirstExit() throws {
        let window: CGWindowID = 22577, destination: CGWindowID = 22578
        let destinationPoint = CGPoint(x: 363, y: 226)
        for entering in [true, false] {
            var crossing = NativeTrackingCrossing(initialHitTime: 20)
            crossing.record(.init(window: window, entering: entering, number: 61,
                                  point: CGPoint(x: 237, y: 226), time: 19), currentHit: { _ in
                XCTFail("A pre-sample packet must not query the current hit")
                return .unavailable
            })
            XCTAssertNil(crossing.region)
            XCTAssertFalse(crossing.replaced(1_646_665))

            crossing.record(.init(window: window, entering: false, number: 1_646_665,
                                  point: destinationPoint, time: 21), currentHit: { point in
                XCTAssertEqual(point, destinationPoint)
                return .window(destination)
            })
            XCTAssertEqual(crossing.region, 1_646_665)
        }
    }

    func testOnlyCompletedMatchingWindowCrossingSuppliesARegion() {
        var crossing = NativeTrackingCrossing()
        crossing.observe(entering: false, number: 7)
        XCTAssertNil(crossing.region)
        crossing.observe(entering: true, number: 7)
        XCTAssertNil(crossing.region)
        crossing.observe(entering: false, number: 8)
        XCTAssertNil(crossing.region)
        crossing.observe(entering: true, number: 9)
        crossing.observe(entering: false, number: 9)
        XCTAssertEqual(crossing.region, 9)
        crossing.observe(entering: true, number: 11)
        XCTAssertNil(crossing.region)
        XCTAssertTrue(crossing.replaced(9))
        XCTAssertFalse(crossing.replaced(11))
        for invalid in [0, -4, Int(UInt32.max) + 1] {
            crossing.observe(entering: true, number: invalid)
            crossing.observe(entering: false, number: invalid)
            XCTAssertNil(crossing.region)
        }
    }
}
