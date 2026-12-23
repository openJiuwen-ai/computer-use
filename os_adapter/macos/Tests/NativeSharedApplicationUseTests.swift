// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeSharedApplicationUseTests: XCTestCase {
    func testHandoffNeedsTheExactLiveScopeAndHolderEvenWhenAnUnrelatedPeerSurvives() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let path = folder.appendingPathComponent("group").path
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let old = try XCTUnwrap(NativeSharedApplicationUse.join(process, existingOnly: false, testPath: path))
        let unrelated = try XCTUnwrap(NativeSharedApplicationUse.join(process, existingOnly: true, testPath: path))
        let scope = UUID().uuidString, holder = UUID()
        XCTAssertNotNil(old.advertise(scope))
        let child = Process(), ready = Pipe(), stop = Pipe()
        child.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        child.arguments = ["-c", """
            import fcntl, hashlib, sys
            path, turn, holder = sys.argv[1:]
            group = open(path, 'r+b')
            fcntl.flock(group, fcntl.LOCK_SH)
            ticket = open(path + '.handoff', 'r+b')
            offset = 4096 + int.from_bytes(hashlib.sha256((turn + holder).encode()).digest()[:7], 'big')
            fcntl.lockf(ticket, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, offset)
            print('Y', flush=True)
            sys.stdin.buffer.read(1)
            """, path, scope, holder.uuidString]
        child.standardInput = stop
        child.standardOutput = ready
        try child.run()
        defer { if child.isRunning { child.terminate(); child.waitUntilExit() } }
        XCTAssertEqual(ready.fileHandleForReading.readData(ofLength: 1), Data("Y".utf8))
        let pid = child.processIdentifier
        XCTAssertTrue(old.hasReceiver(holder, pid: pid, for: scope))
        XCTAssertFalse(old.hasReceiver(holder, pid: pid, for: UUID().uuidString))
        XCTAssertFalse(old.hasReceiver(UUID(), pid: pid, for: scope))
        XCTAssertFalse(old.hasReceiver(holder, pid: pid + 1, for: scope))
        try stop.fileHandleForWriting.close()
        child.waitUntilExit()
        XCTAssertFalse(old.hasReceiver(holder, pid: pid, for: scope))
        XCTAssertFalse(old.retireOnlyTo(holder, pid: pid, for: scope), "An unrelated member cannot accept the original turn")
        XCTAssertEqual(old.retire(), .peer)
        XCTAssertFalse(unrelated.retireOnlyTo(holder, pid: pid, for: scope))
        XCTAssertEqual(unrelated.retire(), .last)
        XCTAssertFalse(FileManager.default.fileExists(atPath: path + ".handoff"))
    }

    func testAnOlderCoordinateOnlyRecordRetainsItsEpochAndPreservedEffect() throws {
        let epoch = UUID()
        let bytes = try JSONSerialization.data(withJSONObject: [
            "epoch": epoch.uuidString, "window": 71, "observed": true, "preserve": true,
            "row": ["window": 71, "x": 10, "y": 12]
        ])
        let value = try JSONDecoder().decode(NativeSharedApplicationUse.Evidence.self, from: bytes)
        XCTAssertEqual(value.epoch, epoch)
        XCTAssertTrue(value.preserve && value.observed)
        XCTAssertEqual(value.row, .init(window: 71, x: 10, y: 12))
        XCTAssertNil(value.rowWitness)
    }

    func testUntypedActivityTicketFromALivePeerStillAllowsProcessPreparation() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let path = folder.appendingPathComponent("lease").path
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let use = try XCTUnwrap(NativeSharedApplicationUse.join(process, existingOnly: false, testPath: path))
        let epoch = try XCTUnwrap(use.submissionEpoch)
        let file = try FileHandle(forWritingTo: URL(fileURLWithPath: path + ".handoff"))
        try file.write(contentsOf: Data((use.generation.uuidString + epoch.uuidString).utf8))
        try file.close()
        XCTAssertEqual(use.currentActivationPost, .window)
        XCTAssertTrue(use.recordActivationPost(.process, during: epoch))
        XCTAssertEqual(use.currentActivationPost, .process)
        XCTAssertEqual(use.retire(), .last)
    }

    func testLastHolderComparesTheOriginalRowConstraintWhenMetadataChanges() {
        let identifier = Data([1])
        let current = NativeRowActivityCleanup.Selected(identifier: identifier, index: 1)
        XCTAssertTrue(current.confirms(.index(1), sameHolder: false))
        XCTAssertFalse(current.confirms(.index(0), sameHolder: true))
        XCTAssertTrue(current.confirms(.identifier(identifier), sameHolder: false))
        XCTAssertFalse(current.confirms(.identifier(Data([2])), sameHolder: true))
        let anonymous = NativeRowActivityCleanup.Selected(identifier: nil, index: nil)
        XCTAssertTrue(anonymous.confirms(nil, sameHolder: true))
        XCTAssertFalse(anonymous.confirms(nil, sameHolder: false))
        XCTAssertFalse(anonymous.confirms(.index(1), sameHolder: true))
    }

    func testTakeoverBeforePublishingEvidenceCannotBeLostAndFreshPreparationCanAcquireCleanup() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let path = folder.appendingPathComponent("lease").path
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let writer = try XCTUnwrap(NativeSharedApplicationUse.join(process, existingOnly: false, testPath: path))
        let observer = try XCTUnwrap(NativeSharedApplicationUse.join(process, existingOnly: true, testPath: path))
        let beforePreparation = try XCTUnwrap(writer.cleanupEpoch)
        XCTAssertNil(observer.evidence)
        observer.invalidateObservation()
        writer.update(.init(epoch: beforePreparation, window: 71, observed: true))
        XCTAssertFalse(writer.allowsCleanup(for: beforePreparation))
        let fresh = try XCTUnwrap(writer.cleanupEpoch)
        XCTAssertNotEqual(beforePreparation, fresh)
        writer.update(.init(epoch: fresh, window: 71, observed: true))
        XCTAssertTrue(observer.allowsCleanup(for: fresh))
        XCTAssertFalse(observer.allowsCleanup(for: beforePreparation))
        XCTAssertEqual(writer.retire(), .peer)
        XCTAssertEqual(observer.retire(), .last)
    }

    func testPeerSurvivesFirstRetirementAndAbandonedGenerationCannotBeInherited() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let path = folder.appendingPathComponent("lease").path
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        func join(_ existing: Bool) -> NativeSharedApplicationUse? {
            NativeSharedApplicationUse.join(process, existingOnly: existing, testPath: path)
        }
        XCTAssertNil(join(true))
        let first = try XCTUnwrap(join(false))
        let second = try XCTUnwrap(join(true))
        XCTAssertEqual(first.generation, second.generation)
        let activation = try XCTUnwrap(first.cleanupEpoch)
        let point = NativeSharedApplicationUse.RowPoint(window: 71, x: 10, y: 12)
        first.update(.init(epoch: activation, window: 71, observed: true,
                           row: point, rowWitness: .init(holderID: first.holderID, address: .index(1))))
        first.recordActivationPost(.window, during: activation)
        XCTAssertEqual(second.currentActivationPost, .window)
        first.recordActivationPost(.focusedWindow, during: activation)
        XCTAssertEqual(second.currentActivationPost, .focusedWindow)
        second.recordActivationPost(.process, during: activation)
        first.recordActivationPost(.focusedWindow, during: activation)
        XCTAssertEqual(second.currentActivationPost, .process)
        first.recordActivationPost(.window, during: activation)
        XCTAssertEqual(second.currentActivationPost, .process)
        XCTAssertEqual(second.evidence?.row, point)
        XCTAssertEqual(second.evidence?.rowWitness?.address, .index(1))
        XCTAssertEqual(second.evidence?.rowWitness?.holderID, first.holderID)
        XCTAssertNotEqual(second.holderID, first.holderID)
        XCTAssertTrue(second.allowsCleanup(for: activation))
        first.invalidateObservation()
        XCTAssertFalse(second.allowsCleanup(for: activation))
        XCTAssertNil(second.currentActivationPost)
        second.recordActivationPost(.process, during: try XCTUnwrap(second.submissionEpoch))
        XCTAssertEqual(first.retire { XCTFail("A peer still owns this activity") }, .peer)
        XCTAssertEqual(second.currentActivationPost, .process)
        var last = 0
        XCTAssertEqual(second.retire { last += 1 }, .last)
        XCTAssertEqual(second.retire { last += 1 }, .unknown)
        XCTAssertEqual(last, 1)
        var abandoned = try XCTUnwrap(join(false)) as NativeSharedApplicationUse?
        let generation = abandoned?.generation
        abandoned?.recordActivationPost(.process, during: try XCTUnwrap(abandoned?.submissionEpoch))
        abandoned = nil
        XCTAssertNil(join(true))
        let new = try XCTUnwrap(join(false))
        XCTAssertNotEqual(new.generation, generation)
        XCTAssertNil(new.currentActivationPost)
        XCTAssertEqual(new.retire(), .last)
    }
}
