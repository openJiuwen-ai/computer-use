// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeResultRowSettlingTests: XCTestCase {
    private func stamp(_ epoch: Int) -> NativeAppObserver.Stamp {
        .init(session: "session", application: "app", incarnation: "process", token: "process:\(epoch)")
    }

    private func observation(button: String) -> NativeCollectedObservation {
        let nodes: [NativeCollectedObservation.Node] = ["window", "independent-content", button].map {
            .init(id: $0, requested: [], values: [:], statuses: [:], actions: [:], read: .record([:]), nativeReads: [:])
        }
        return .init(session: "session", surface: "window-surface", stamp: .init(id: "original", startedAt: 1,
                     completedAt: 2), roots: ["window"], nodes: nodes, relations: [])
    }

    private let replacement = NativeRecycledButtonRows.Change(listRef: "original-list", order: ["second", "first"],
                                                               rowRef: "first", buttonRef: "old-button")

    private func assertObservation(_ observation: NativeCollectedObservation, button: String,
                                   file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertEqual(observation.session, "session", file: file, line: line)
        XCTAssertEqual(observation.surface, "window-surface", file: file, line: line)
        XCTAssertEqual(observation.stamp.id, "original", file: file, line: line)
        XCTAssertEqual(observation.roots, ["window"], file: file, line: line)
        XCTAssertEqual(observation.nodes.map(\.id), ["window", "independent-content", button],
                       file: file, line: line)
    }

    func testUnrelatedEarlyLayoutWakeKeepsWaitingForOriginalListToChange() async throws {
        var time = 2.0
        var epoch = 0
        var probedEpochs = [Int]()
        var refreshed = [String]()
        let scheduler = NativeResultRowSettling(deadline: 3, wait: { previous, _ in
            XCTAssertEqual(previous, self.stamp(epoch))
            if epoch >= 2 { return nil }
            time += 0.04
            epoch += 1
            return self.stamp(epoch)
        }, clock: { time }, sleep: { time += $0 })
        scheduler.stage(stamp: stamp(0), probe: { _ in
            probedEpochs.append(epoch)
            return epoch == 2 ? .changed(self.replacement) : .pending
        }, refresh: { change, _ in
            refreshed.append(change.listRef)
            XCTAssertEqual(change.buttonRef, "old-button")
            return self.observation(button: "new-button")
        })

        let result = try await scheduler.settle(original: observation(button: "old-button"))

        XCTAssertEqual(probedEpochs.filter { $0 > 0 }, [1, 2])
        XCTAssertEqual(refreshed, ["original-list"])
        assertObservation(result, button: "new-button")
    }

    func testQuietObserverTimeoutStillProbesForChange() async throws {
        var time = 2.0
        var waits = 0
        var probedAfterTimeout = false
        let scheduler = NativeResultRowSettling(deadline: 3, wait: { previous, milliseconds in
            XCTAssertEqual(previous, self.stamp(0))
            time += Double(milliseconds) / 1_000
            waits += 1
            return nil
        }, clock: { time }, sleep: { time += $0 })
        scheduler.stage(stamp: stamp(0), probe: { _ in
            guard waits > 0 else { return .pending }
            probedAfterTimeout = true
            return .changed(self.replacement)
        }, refresh: { _, _ in self.observation(button: "new-button") })

        let result = try await scheduler.settle(original: observation(button: "old-button"))

        XCTAssertTrue(probedAfterTimeout)
        XCTAssertEqual(waits, 1)
        assertObservation(result, button: "new-button")
    }

    func testEarlyCollectionLeavesTimeToObserveLateReplacementWithinTheReadBudget() async throws {
        var time = 2.0
        let deadline = 3.14
        let scheduler = NativeResultRowSettling(deadline: deadline, wait: { previous, milliseconds in
            time += Double(milliseconds) / 1_000
            return previous
        }, clock: { time }, sleep: { time += $0 })
        scheduler.stage(stamp: stamp(0), probe: { cutoff in
            XCTAssertLessThanOrEqual(cutoff, deadline)
            return time >= 2.78 ? .changed(self.replacement) : .pending
        }, refresh: { _, cutoff in
            XCTAssertEqual(cutoff, deadline)
            return self.observation(button: "new-button")
        })

        let result = try await scheduler.settle(original: observation(button: "old-button"))

        XCTAssertLessThanOrEqual(time, deadline)
        assertObservation(result, button: "new-button")
    }

    func testOriginalListProofGetsTheTailBudgetBeforeAnAppWideFocusQuery() {
        var remainingMilliseconds = 35
        let probe = NativeResultRowSettling.Probe.inspect(originalListChange: {
            remainingMilliseconds >= 10 ? self.replacement : nil
        }, editorChanged: {
            remainingMilliseconds = 0
            return false
        })

        guard case .changed(let change) = probe else {
            return XCTFail("The original list can be read without first spending its budget on app-wide focus")
        }
        XCTAssertEqual(change.listRef, "original-list")
        XCTAssertEqual(remainingMilliseconds, 35)
    }

    func testQuietLateIntervalDoesNotSkipTheOriginalListAfterSchedulerJitter() async throws {
        var time = 2.0
        let scheduler = NativeResultRowSettling(deadline: 3.49, wait: { previous, milliseconds in
            time += Double(milliseconds) / 1_000
            return previous
        }, clock: { time }, sleep: { time += $0 + ($0 > 0.2 ? 0.045 : 0) })
        scheduler.stage(stamp: stamp(0), probe: { _ in
            time >= 3.07 ? .changed(self.replacement) : .pending
        }, refresh: { _, _ in self.observation(button: "new-button") })

        let result = try await scheduler.settle(original: observation(button: "old-button"))

        assertObservation(result, button: "new-button")
    }

    func testExpiryKeepsOriginalObservationWhenNoReplacementWasConfirmed() async throws {
        var time = 2.0
        var waited = false
        let deadline = 2.4
        let scheduler = NativeResultRowSettling(deadline: deadline, wait: { _, milliseconds in
            time += Double(milliseconds) / 1_000
            waited = true
            return nil
        }, clock: { time }, sleep: { time += $0 })
        scheduler.stage(stamp: stamp(0), probe: { cutoff in
            XCTAssertLessThanOrEqual(cutoff, deadline)
            return .pending
        }, refresh: { _, _ in
            XCTFail("An unchanged list must not be refreshed")
            return self.observation(button: "new-button")
        })

        let result = try await scheduler.settle(original: observation(button: "old-button"))

        XCTAssertTrue(waited)
        XCTAssertLessThanOrEqual(time, deadline)
        assertObservation(result, button: "old-button")
    }

    func testStaleFocusStopsWithoutWaitingForAnotherLayoutWake() async throws {
        var time = 2.0
        var wakes = 0
        let scheduler = NativeResultRowSettling(deadline: 3, wait: { _, _ in
            time += 0.04
            wakes += 1
            return self.stamp(wakes)
        }, clock: { time }, sleep: { time += $0 })
        scheduler.stage(stamp: stamp(0), probe: { _ in wakes == 0 ? .pending : .retired }, refresh: { _, _ in
            XCTFail("A list whose editor lost focus must not be refreshed")
            return self.observation(button: "new-button")
        })

        let result = try await scheduler.settle(original: observation(button: "old-button"))

        XCTAssertEqual(wakes, 1)
        assertObservation(result, button: "old-button")
    }

    func testCancellationDuringWaitPropagatesWithoutReturningOriginal() async throws {
        let scheduler = NativeResultRowSettling(deadline: 3, wait: { _, _ in
            throw CancellationError()
        }, clock: { 2 }, sleep: { _ in XCTFail("Cancellation must end the wait") })
        scheduler.stage(stamp: stamp(0), probe: { _ in .pending }, refresh: { _, _ in
            XCTFail("Cancellation must end probing")
            return self.observation(button: "new-button")
        })

        do {
            _ = try await scheduler.settle(original: observation(button: "old-button"))
            XCTFail("A cancelled observation cannot succeed")
        } catch is CancellationError {
            // Cancellation is distinct from quiet expiry of the optional wait.
        }
    }
}
