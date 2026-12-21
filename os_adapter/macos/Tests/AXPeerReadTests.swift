// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import Foundation
import XCTest
@testable import ComputerUseDriver

@MainActor final class AXPeerReadTests: XCTestCase {
    private final class Calls: @unchecked Sendable {
        private let lock = NSLock()
        private var readers = 0
        private(set) var highWater = 0
        private(set) var pids = [pid_t]()
        func read(_ element: AXUIElement, _ demand: AXPeerRead.Demand, _ deadline: TimeInterval) -> AXPeerRead.Packet? {
            var pid: pid_t = 0
            _ = AXUIElementGetPid(element, &pid)
            lock.withLock {
                readers += 1
                highWater = max(readers, highWater)
                pids.append(pid)
            }
            defer { lock.withLock { readers -= 1 } }
            guard pid != 997 else { return nil }
            return .init(writable: [String(pid): true])
        }
    }

    func testFreshWindowUsesDirectoryHintsBeforeFirstRegistrationAndPublishesEachLiveValueInOrder() throws {
        final class Owner: NSRunningApplication, @unchecked Sendable {
            override var processIdentifier: pid_t { getpid() }
        }
        let owner = Owner(), registry = ApplicationElements()
        let root = AXUIElementCreateApplication(900_001)
        let leaves = (900_002..<900_006).map { AXUIElementCreateApplication(pid_t($0)) }
        let calls = Calls()
        var synchronous = 0
        @Sendable func values(_ element: AXUIElement, fields: [String]) -> CFArray {
            var pid: pid_t = 0
            AXUIElementGetPid(element, &pid)
            return fields.map { name -> CFTypeRef in
                switch name {
                case kAXRoleAttribute: return (pid == 900_001 ? kAXWindowRole : kAXButtonRole) as CFString
                case kAXTitleAttribute: return "title-\(pid)" as CFString
                case kAXChildrenAttribute: return [] as CFArray
                default: return "" as CFString
                }
            } as CFArray
        }
        let reader = NativeFactCollector(
            registry: registry, inspection: .init(registry: registry),
            attributes: .init(
                batch: { element, fields in
                    if element != root { synchronous += 1 }
                    return (.success, values(element, fields: fields))
                }, single: { _, _ in (.noValue, nil) }),
            relations: .init(
                count: { element, name in (.success, element == root && name == kAXChildrenAttribute ? leaves.count : 0)
                }, range: { _, _, _ in (.success, leaves as CFArray) }, single: { _, _ in (.noValue, nil) }),
            readIdentity: { _ in .value(.init(values: [kAXRoleAttribute: kAXButtonRole])) }, captureSubtree: nil,
            peerQuery: { element, demand, until in
                _ = calls.read(element, demand, until)
                guard case .control(_, _, let profile, let extras) = demand else { return nil }
                let names = [kAXTitleAttribute, kAXRoleAttribute, kAXChildrenAttribute]
                let catalogue = AXFactEncoding.AttributeCatalogue(status: .success, raw: names as CFArray)
                let selection = profile.select(catalogue, identity: true)
                let plan = AXAttributeReader.Plan(selection.fields, extras: extras, deferRange: selection.deferRange)
                return .init(
                    catalogue: catalogue, selection: selection,
                    attributes: .init(fields: plan.fields, raw: values(element, fields: plan.fields)))
            })
        let target = ApplicationElements.Target(
            application: owner, launched: owner.launchDate, element: root, scope: "surface", role: kAXWindowRole,
            identity: .init(facts: .init(values: [kAXRoleAttribute: kAXWindowRole])))
        let now = ProcessInfo.processInfo.systemUptime
        let hints = NativeWindowLeafHints(
            process: try XCTUnwrap(NativeProcessIdentity.read(getpid())),
            roles: Dictionary(uniqueKeysWithValues: leaves.map { ($0, kAXButtonRole) }))
        let result = try reader.collect(
            "window", session: "driver", fields: [kAXRoleAttribute, kAXTitleAttribute], maxNodes: 128, maxDepth: 8,
            actionDetail: .none, windowRead: .init(),
            prepared: .init(target: target, began: 0, at: now, budget: .init(collectionDeadline: now + 2)),
            leafHints: hints)
        XCTAssertEqual(
            result.nodes.compactMap { $0.values[kAXTitleAttribute] as? String },
            (900_001..<900_006).map { "title-\($0)" })
        XCTAssertEqual(calls.pids.sorted(), (900_002..<900_006).map(pid_t.init))
        XCTAssertEqual(synchronous, 0)
    }

    func testChunkQueriesOnlyDistinctEligibleSiblingsAndReturnsEachAtItsOwnPosition() throws {
        let calls = Calls()
        var nodes = (990..<1024).map { AXUIElementCreateApplication(pid_t($0)) }
        nodes[5] = nodes[4]
        let slice = nodes.dropFirst(2)
        let deadline = ProcessInfo.processInfo.systemUptime + 2
        var page = AXPeerRead.Page()
        for index in slice.indices {
            let packet = try page.take(
                index, from: slice, until: deadline, demand: .surface, eligible: { $0 != nodes[10] }, query: calls.read)
            if index == slice.startIndex { XCTAssertLessThanOrEqual(calls.pids.count, 12) }
            if [5, 7, 10].contains(index) {
                XCTAssertNil(packet)
            } else {
                XCTAssertEqual(packet?.writable[String(990 + index)], true)
            }
        }
        XCTAssertEqual(calls.pids.sorted(), (992..<1024).filter { $0 != 995 && $0 != 1000 }.map(pid_t.init))
        XCTAssertLessThanOrEqual(calls.highWater, 3)
    }

    func testAnEntirelyUnavailableGroupDisablesSpeculationForTheRestOfItsPage() throws {
        let calls = Calls()
        let nodes = (1002..<1042).map { AXUIElementCreateApplication(pid_t($0)) }
        var page = AXPeerRead.Page()
        let deadline = ProcessInfo.processInfo.systemUptime + 2
        for index in nodes.indices {
            let result = try page.take(
                index, from: nodes[...], until: deadline, demand: .surface, eligible: { _ in true }
            ) { node, demand, stop in
                _ = calls.read(node, demand, stop)
                return nil
            }
            XCTAssertNil(result)
        }
        XCTAssertEqual(calls.pids.sorted(), Array(1002..<1014).map(pid_t.init))
    }

    func testExpiryAndSmallOrIneligibleGroupsNeverStartParallelProbes() throws {
        let calls = Calls()
        let nodes = (990..<998).map { AXUIElementCreateApplication(pid_t($0)) }
        for (count, available) in [(8, false), (2, true), (0, true)] {
            var page = AXPeerRead.Page()
            let deadline = ProcessInfo.processInfo.systemUptime + (available ? 1 : -1)
            XCTAssertNil(
                try page.take(
                    0, from: nodes[...], until: deadline, demand: .surface,
                    eligible: { nodes.prefix(count).contains($0) }, query: calls.read))
        }
        XCTAssertEqual(calls.pids, [])
    }

    func testCancellationPreventsProbingOrReturningAnEarlierSibling() async throws {
        let calls = Calls()
        let task = Task { @MainActor in
            let nodes = (990..<1002).map { AXUIElementCreateApplication(pid_t($0)) }
            var batch = AXPeerRead.Page()
            let deadline = ProcessInfo.processInfo.systemUptime + 2
            _ = try batch.take(
                0, from: nodes[...], until: deadline, demand: .surface, eligible: { _ in true }, query: calls.read)
            withUnsafeCurrentTask { $0?.cancel() }
            _ = try batch.take(
                1, from: nodes[...], until: deadline, demand: .surface, eligible: { _ in true }, query: calls.read)
        }
        do {
            try await task.value
            XCTFail("the second result should not escape cancellation")
        } catch is CancellationError {}
    }
}
