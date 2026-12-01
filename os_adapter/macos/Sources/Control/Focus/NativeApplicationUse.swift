// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// A host turn can own several completed writes. An operation keeps its own
/// scope alive until paired input and cleanup have both finished.
struct NativeApplicationUse: Hashable, Sendable {
    @TaskLocal static var current: Self?
    let scope: String
    let operation: String

    static func scopeID(_ value: Any?) throws -> String {
        let stringValue = try string(value, label: "activityScope")
        guard let id = UUID(uuidString: stringValue) else {
            throw DriverError("invalid application activity scope", code: .invalidRequest)
        }
        return id.uuidString
    }
}

struct NativeApplicationUseOwners {
    private enum Operation { case current, interrupted }
    private var operations: [String: [String: Operation]] = [:]
    private var instances: [NativeProcessIdentity: Set<String>] = [:]
    private var ended = Set<String>()

    func checkAdmission(_ scope: String) throws {
        guard !ended.contains(scope) else {
            throw DriverError("the host ended this application activity scope", code: .staleTarget)
        }
    }

    mutating func begin(_ use: NativeApplicationUse) {
        operations[use.scope, default: [:]][use.operation] = .current
    }

    func isCurrent(_ use: NativeApplicationUse) -> Bool { operations[use.scope]?[use.operation] == .current }

    mutating func use(_ process: NativeProcessIdentity, by use: NativeApplicationUse) {
        guard isCurrent(use) else { return }
        instances[process, default: []].insert(use.scope)
    }

    func isHeld(_ process: NativeProcessIdentity) -> Bool { instances[process] != nil }
    func held(by scope: String) -> [NativeProcessIdentity]? {
        guard operations[scope] == nil else { return nil }
        return instances.compactMap { $0.value.contains(scope) ? $0.key : nil }
    }
    func sharedLocally(_ process: NativeProcessIdentity) -> Bool { (instances[process]?.count ?? 0) > 1 }
    mutating func remove(_ process: NativeProcessIdentity, from scope: String) {
        instances[process]?.remove(scope)
        if instances[process]?.isEmpty == true { instances.removeValue(forKey: process) }
    }
    var hasOpenWrites: Bool { !operations.isEmpty }

    mutating func invalidateObservation() {
        instances.removeAll()
        // The interrupted gesture must still finish its original release.
        // It cannot resume business input or preparation after the desktop returns.
        for scope in Array(operations.keys) {
            operations[scope] = operations[scope]?.mapValues { _ in .interrupted }
        }
    }

    mutating func end(_ scope: String) -> (released: [NativeProcessIdentity], pending: Bool) {
        ended.insert(scope)
        guard operations[scope] == nil else { return ([], true) }
        return (detach(scope), false)
    }

    mutating func finish(_ use: NativeApplicationUse) -> [NativeProcessIdentity] {
        guard operations[use.scope]?.removeValue(forKey: use.operation) != nil,
              operations[use.scope]?.isEmpty == true else { return [] }
        operations.removeValue(forKey: use.scope)
        return ended.contains(use.scope) ? detach(use.scope) : []
    }

    private mutating func detach(_ scope: String) -> [NativeProcessIdentity] {
        var released: [NativeProcessIdentity] = []
        for process in Array(instances.keys) where instances[process]?.remove(scope) != nil {
            if instances[process]?.isEmpty == true {
                instances.removeValue(forKey: process)
                released.append(process)
            }
        }
        return released
    }
}
