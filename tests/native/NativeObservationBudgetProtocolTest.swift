// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

// The parser borrows an existing operation. Replace its OS-backed receiver,
// not the production request decoder, query schema, model, or wire validators.
@MainActor final class NativeOperation {
    let writable: Bool
    var active = true
    var acceptsTarget = true
    private(set) var checks = 0
    private(set) var targetChecks = [String]()

    init(writable: Bool = false) { self.writable = writable }
    func check() throws {
        checks += 1
        if !active { throw DriverError("operation ended", code: .executionFailed) }
    }
    func permits(_ target: [String: Any]) -> Bool {
        targetChecks.append("scope")
        return acceptsTarget && target["session"] as? String == "original-session"
    }
    func permitsObservation(_ target: [String: Any]) -> Bool {
        targetChecks.append("nodes")
        return acceptsTarget && target["session"] as? String == "original-session"
    }
}

enum WindowSharing {
    static var userStopFailure: DriverError { DriverError("test sharing stopped", code: .desktopUnavailable) }
}

@main struct NativeObservationBudgetProtocolTest {
    @MainActor static let nodes: [String: Any] = [
        "kind": "nodes", "fields": ["AXRole"], "maxNodes": 8, "maxDepth": 2
    ]
    @MainActor static let surfaces: [String: Any] = ["kind": "surfaces", "application": "observed-application"]

    @MainActor static func decode(
        _ query: [String: Any], budget: Any? = nil, operation: NativeOperation,
        target: [String: Any] = ["session": "original-session"]
    ) throws -> NativeReadRequest {
        var raw: [String: Any] = ["operation": "operation-1", "target": target, "query": query]
        if let budget { raw["observationBudgetMs"] = budget }
        return try ResolveNativeReadRequestPass.run(raw) { id in
            precondition(id as? String == "operation-1", "parser must borrow the existing operation")
            return operation
        }
    }

    @MainActor static func reject(_ expected: FailureCode, _ run: () throws -> Void) throws {
        do { try run() }
        catch let error as DriverError {
            precondition(error.code == expected, "unexpected classification: \(error)")
            precondition(error.effect == nil || error.effect == .none, "decode must have no input effect")
            return
        }
        throw DriverError("parser accepted a request outside the optional observation contract")
    }

    @MainActor static func acceptedReads() throws {
        for query in [nodes, surfaces, surfaces.merging(["profile": "visual"]) { _, new in new }] {
            for milliseconds in [1, 100, 120_000] {
                let op = NativeOperation()
                let request = try decode(query, budget: milliseconds, operation: op)
                precondition(request.operation === op && op.checks == 1)
                precondition(request.params["observationBudgetMs"] as? Int == milliseconds)
                // Reflection lets this exact harness compile against the old
                // model too: the negative control must fail at wire decoding,
                // rather than merely fail to compile due to the added property.
                let field = Mirror(reflecting: request).children.first { $0.label == "observationBudgetMs" }
                precondition(field?.value as? Int == milliseconds, "decoded model lost the soft budget")
                precondition(op.targetChecks == [query["kind"] as? String == "nodes" ? "nodes" : "scope"])
            }
        }
    }

    @MainActor static func malformedBudgets() throws {
        let invalid: [Any] = [0, -1, 0.5, 1.5, 120_001, true, false, "100", NSNull(),
                              Double.infinity, -Double.infinity, Double.nan, [100]]
        for query in [nodes, surfaces] {
            for value in invalid {
                let op = NativeOperation()
                try reject(.invalidRequest) { _ = try decode(query, budget: value, operation: op) }
                precondition(op.targetChecks.isEmpty, "invalid budget must not proceed to target access")
            }
        }
    }

    @MainActor static func restrictedQueries() throws {
        let otherQueries: [[String: Any]] = [
            ["kind": "applications"], ["kind": "launch"],
            ["kind": "windowCatalogue", "appName": "Editor"],
            ["kind": "surfaceBatch", "applications": ["observed-application"]],
            ["kind": "roots", "application": "observed-application"],
            ["kind": "inputContext", "within": [String]()],
            ["kind": "relation", "property": "AXChildren", "cursor": NSNull(), "limit": 2],
            ["kind": "capturedText", "textRef": "text-1", "offset": 0, "length": 2]
        ]
        for query in [nodes, surfaces] {
            let op = NativeOperation(writable: true)
            try reject(.invalidRequest) { _ = try decode(query, budget: 100, operation: op) }
            precondition(op.targetChecks.isEmpty)
        }
        for query in otherQueries {
            let op = NativeOperation()
            try reject(.invalidRequest) { _ = try decode(query, budget: 100, operation: op) }
            precondition(op.targetChecks.isEmpty)
        }
        // Absence of the new field preserves all old read/write query shapes.
        for writable in [false, true] {
            for query in [nodes, surfaces] + otherQueries {
                let op = NativeOperation(writable: writable)
                let request = try decode(query, operation: op)
                precondition(request.operation === op && op.checks == 1 && op.targetChecks.count == 1)
                precondition(request.params["observationBudgetMs"] == nil)
            }
        }
    }

    @MainActor static func existingScopeChecks() throws {
        for query in [nodes, surfaces] {
            let stale = NativeOperation()
            stale.acceptsTarget = false
            try reject(.staleTarget) { _ = try decode(query, budget: 100, operation: stale) }
            let changedSession = NativeOperation()
            try reject(.staleTarget) {
                _ = try decode(query, budget: 100, operation: changedSession, target: ["session": "other-session"])
            }
            let ended = NativeOperation()
            ended.active = false
            try reject(.executionFailed) { _ = try decode(query, budget: 100, operation: ended) }
            precondition(ended.targetChecks.isEmpty)
        }
    }

    @MainActor static func main() {
        do {
            try acceptedReads()
            try malformedBudgets()
            try restrictedQueries()
            try existingScopeChecks()
            print("NativeObservationBudgetProtocol: bounded read queries, malformed budgets, legacy shapes and scope checks passed")
        } catch {
            print("NativeObservationBudgetProtocol failed: \(error)")
            exit(1)
        }
    }
}
