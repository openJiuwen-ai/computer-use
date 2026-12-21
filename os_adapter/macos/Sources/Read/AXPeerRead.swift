// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Short, synchronous groups of independent public AX getters. Only the
/// owner of a relation page schedules queries and consumes their results.
/// Identity, topology, budgets, registration and writes remain on that owner.
enum AXPeerRead {
    enum Demand: Sendable {
        case surface
        case response
        case control(
            writable: [String], actions: NativeActionDetail, profile: AXAttributeReader.Profile, extras: [String])
    }
    struct Packet {
        var surface: CFArray?
        var response: CFArray?
        var catalogue: AXFactEncoding.AttributeCatalogue?
        var selection: AXAttributeReader.Selection?
        var attributes: AXAttributeReader.Packet?
        var writable = [String: Bool]()
        var names: CFArray?
        var descriptions = [String: CFString]()
    }
    typealias Query = @Sendable (AXUIElement, Demand, TimeInterval) -> Packet?

    // A proxy has exactly one worker per group. Workers never share a
    // proxy, access the registry or bind a result. concurrentPerform joins
    // them before the calling actor reads a packet or touches a proxy again.
    private final class Job: @unchecked Sendable {
        let element: AXUIElement
        var result: Packet?
        init(_ element: AXUIElement) { self.element = element }
    }

    @MainActor struct Page {
        private var end = 0
        private var packets = [AXUIElement: Packet]()

        mutating func take(
            _ index: Int, from elements: ArraySlice<AXUIElement>, until: TimeInterval, demand: Demand,
            eligible: (AXUIElement) -> Bool, query: Query
        ) throws -> Packet? {
            try Task.checkCancellation()
            let deadline = min(until, RequestDiagnostics.deadline ?? .infinity)
            let now = ProcessInfo.processInfo.systemUptime
            guard now < deadline else { return nil }
            if index >= end {
                end = min(index + 12, elements.endIndex)
                packets.removeAll(keepingCapacity: true)
                guard end - index >= 3, deadline - now > 0.004 else { return nil }
                var seen = Set<AXUIElement>()
                let jobs = elements[index..<end].compactMap { node in
                    eligible(node) && seen.insert(node).inserted ? Job(node) : nil
                }
                guard jobs.count >= 3 else { return nil }
                let stop = min(deadline, now + 0.024)
                DispatchQueue.concurrentPerform(iterations: 3) { worker in
                    for i in stride(from: worker, to: jobs.count, by: 3) {
                        guard ProcessInfo.processInfo.systemUptime < stop else { return }
                        jobs[i].result = query(jobs[i].element, demand, stop)
                    }
                }
                try Task.checkCancellation()
                guard ProcessInfo.processInfo.systemUptime < deadline else { return nil }
                for job in jobs { packets[job.element] = job.result }
                // Stop probing this page if the provider could not serve
                // even one group. Every caller still has the ordinary getter.
                if packets.isEmpty { end = elements.endIndex }
            }
            return packets.removeValue(forKey: elements[index])
        }
    }

    static func read(_ element: AXUIElement, _ demand: Demand, _ until: TimeInterval) -> Packet? {
        let remaining = until - ProcessInfo.processInfo.systemUptime
        guard remaining >= 0.001, AXMessaging.configure(element, timeout: Float(min(0.010, remaining))) == .success
        else { return nil }
        defer { AXMessaging.configure(element) }
        func active() -> Bool { ProcessInfo.processInfo.systemUptime < until }
        var packet = Packet()
        switch demand {
        case .surface, .response:
            let keys: [String]
            if case .response = demand { keys = NativeResponseEvidence.fields }
            else { keys = [kAXRoleAttribute, kAXChildrenAttribute] }
            var raw: CFArray?
            guard AXUIElementCopyMultipleAttributeValues(element, keys as CFArray, [], &raw) == .success, let raw,
                CFArrayGetCount(raw) == keys.count
            else { return nil }
            if case .response = demand { packet.response = raw }
            else { packet.surface = raw }
        case .control(let writable, let actions, let profile, let extras):
            var raw: CFArray?
            guard AXUIElementCopyAttributeNames(element, &raw) == .success, let raw else { return nil }
            let catalogue = AXFactEncoding.AttributeCatalogue(status: .success, raw: raw)
            guard let names = catalogue.declared, !names.contains("") else { return nil }
            packet.catalogue = catalogue
            let selection = profile.select(catalogue, identity: true)
            let plan = AXAttributeReader.Plan(selection.fields, extras: extras, deferRange: selection.deferRange)
            let fields = plan.fields
            var values: CFArray?
            guard !fields.isEmpty, active(),
                AXUIElementCopyMultipleAttributeValues(element, fields as CFArray, [], &values) == .success, let values,
                CFArrayGetCount(values) == fields.count
            else { return nil }
            packet.selection = selection
            packet.attributes = .init(fields: fields, raw: values)
            for name in writable {
                guard active() else { return nil }
                var value = DarwinBoolean(false)
                if AXUIElementIsAttributeSettable(element, name as CFString, &value) == .success {
                    packet.writable[name] = value.boolValue
                }
            }
            if actions != .none, active() {
                var raw: CFArray?
                if AXUIElementCopyActionNames(element, &raw) == .success, let raw, CFArrayGetCount(raw) <= 8,
                    let names = raw as? [String], Set(names).count == names.count,
                    names.allSatisfy({
                        $0.utf16.count <= 256 && !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                    })
                {
                    packet.names = raw
                    if actions == .full {
                        for name in names {
                            guard active() else { return nil }
                            var description: CFString?
                            if AXUIElementCopyActionDescription(element, name as CFString, &description) == .success {
                                packet.descriptions[name] = description
                            }
                        }
                    }
                }
            }
        }
        return active() ? packet : nil
    }
}
