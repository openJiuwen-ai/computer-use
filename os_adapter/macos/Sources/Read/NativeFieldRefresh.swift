// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// A window read still obtains the live native values for every reached
/// object, including silent changes. Only the lossless scalar projection
/// of identical slots can survive. References, pages, actions, writable
/// flags and parameterized reads are owned by the current collection.
@MainActor struct NativeFieldRefresh {
    typealias Record = NativeCollectedObservation.Record
    struct Scope: Equatable {
        let session: String
        let surface: String
        let root: String
        private let fields: [[UInt8]]

        init(session: String, surface: String, root: String, fields: [String]) {
            self.session = session
            self.surface = surface
            self.root = root
            // Explicit reads can add a separate AXSelectedTextRange getter.
            // It never enters a reused row. If included in the batch, the
            // exact slot comparison below still requires its current value.
            self.fields = fields.filter { $0 != kAXSelectedTextRangeAttribute }.map { Array($0.utf8) }
        }
    }
    struct Row {
        var values = Record()
        var statuses = [String: Record]()
        var nativeValues = [String: NativeObservationEncoding.CapturedValue]()
        var reads = [String: NativeCollectedObservation.AttributeRead]()
        fileprivate(set) var partial = false
    }
    struct Baseline {
        fileprivate let scope: Scope
        fileprivate var rows = [String: Entry]()
    }
    fileprivate struct Entry {
        let slots: [Slot]
        let row: Row
    }
    fileprivate struct Slot: Equatable {
        let name: String
        let index: Int
        let value: Scalar
    }
    /// Swift String equality canonicalizes Unicode, CFEqual can coerce
    /// numeric types, and ordinary floating point equality loses signed zero.
    fileprivate enum Scalar: Equatable {
        case string([UInt16]), boolean(Bool), integer(Int, String), floating(Int, UInt64)
        case error(Int32), point(UInt64, UInt64), size(UInt64, UInt64), range(Int, Int)

        init?(_ value: CFTypeRef, textBudget: inout Int) {
            let type = CFGetTypeID(value)
            if type == CFStringGetTypeID() {
                let string = unsafeDowncast(value, to: CFString.self)
                let length = CFStringGetLength(string)
                guard length <= textBudget else { return nil }
                textBudget -= length
                var units = [UInt16](repeating: 0, count: length)
                if length > 0 { CFStringGetCharacters(string, CFRange(location: 0, length: length), &units) }
                self = .string(units)
            } else if type == CFBooleanGetTypeID(), let number = value as? NSNumber {
                self = .boolean(number.boolValue)
            } else if type == CFNumberGetTypeID(), let scalar = value as? NSNumber {
                let number = unsafeDowncast(value, to: CFNumber.self)
                let kind = Int(CFNumberGetType(number).rawValue)
                self =
                    CFNumberIsFloatType(number)
                    ? .floating(kind, scalar.doubleValue.bitPattern) : .integer(kind, scalar.stringValue)
            } else if type == AXValueGetTypeID() {
                let raw = unsafeDowncast(value, to: AXValue.self)
                switch AXValueGetType(raw) {
                case .axError:
                    var error = AXError.failure
                    guard AXValueGetValue(raw, .axError, &error), error == .attributeUnsupported || error == .noValue
                    else { return nil }
                    self = .error(error.rawValue)
                case .cgPoint:
                    var point = CGPoint.zero
                    guard AXValueGetValue(raw, .cgPoint, &point) else { return nil }
                    self = .point(Double(point.x).bitPattern, Double(point.y).bitPattern)
                case .cgSize:
                    var size = CGSize.zero
                    guard AXValueGetValue(raw, .cgSize, &size) else { return nil }
                    self = .size(Double(size.width).bitPattern, Double(size.height).bitPattern)
                case .cfRange:
                    var range = CFRange()
                    guard AXValueGetValue(raw, .cfRange, &range) else { return nil }
                    self = .range(range.location, range.length)
                default: return nil
                }
            } else {
                return nil
            }
        }
    }

    private let prior: [String: Entry]
    private var updated: Baseline
    private var pending = [(id: String, index: Int, slots: [Slot])]()

    init(scope: Scope, previous: Baseline?) {
        prior = previous?.scope == scope ? previous?.rows ?? [:] : [:]
        updated = .init(scope: scope)
    }

    mutating func sample(
        _ id: String, index: Int, fields: [AXAttributeReader.Field], selected: Set<String>, remaining: Int
    ) -> Row? {
        // One prior window, bounded independently of traversal and pagination.
        guard updated.rows.count + pending.count < 1024, fields.count <= 64 else { return nil }
        var slots = [Slot]()
        slots.reserveCapacity(fields.count)
        // At most three UTF-8 bytes per UTF-16 code unit. An exact preview
        // near the global text budget must still take the truncation path.
        var textBudget = min(2048, remaining / 3)
        for field in fields where selected.contains(field.name) {
            // A supplementary individual getter always materializes separately.
            guard let position = field.batchIndex else { continue }
            guard field.status == .success, !field.timedOut, let value = field.value,
                let scalar = Scalar(value, textBudget: &textBudget)
            else { return nil }
            slots.append(.init(name: field.name, index: position, value: scalar))
        }
        guard !slots.isEmpty else { return nil }
        if let entry = prior[id], entry.slots == slots {
            updated.rows[id] = entry
            return entry.row
        }
        pending.append((id, index, slots))
        // A scroll often changes only AXPosition. Leave changed fields to
        // the normal encoder, including their status and native read record.
        // A changed layout of the request itself needs a new projection.
        guard let entry = prior[id], slots.count == entry.slots.count else { return nil }
        var stable = entry.row
        for (old, slot) in zip(entry.slots, slots) where old != slot {
            guard old.index == slot.index, old.name == slot.name else { return nil }
            stable.values[slot.name] = nil
            stable.statuses[slot.name] = nil
            stable.nativeValues[slot.name] = nil
            stable.reads[slot.name] = nil
        }
        stable.partial = true
        return stable.reads.isEmpty ? nil : stable
    }

    func finish(window: NativeCollectedObservation) -> Baseline? {
        guard window.nodes.count >= 32, window.session == updated.scope.session,
            window.surface == updated.scope.surface, window.roots == [updated.scope.root]
        else { return nil }
        if !window.stopReasons.isEmpty {
            // A deliberate page break can limit the window without losing
            // the values of reached objects. Never store membership, a
            // continuation token or an assertion that the rest is unchanged.
            guard window.stopReasons == ["partial native relation: " + kAXChildrenAttribute] else { return nil }
            var prefix = false
            for edge in window.relations where edge["state"] as? String == "partial" {
                guard edge["property"] as? String == kAXChildrenAttribute, edge["certainty"] as? String == "confirmed",
                    edge["offset"] as? Int == 0, edge["unavailablePositions"] == nil, edge["cursor"] is String
                else { return nil }
                prefix = true
            }
            guard prefix else { return nil }
        }
        return finish(window.nodes)
    }

    /// Capture only resolved, immutable values. A miss, stale registration or
    /// truncation can never supply an incomplete row to the next refresh.
    func finish(_ nodes: [NativeCollectedObservation.Node]) -> Baseline {
        var next = updated
        entries: for item in pending {
            guard nodes.indices.contains(item.index), nodes[item.index].id == item.id else { continue }
            let node = nodes[item.index]
            var row = Row()
            for slot in item.slots {
                let name = slot.name
                guard case .batch(slot.index) = node.nativeReads[name] else { continue entries }
                if let status = node.statuses[name] {
                    guard case .error = slot.value, status["wrappedNativeValue"] != nil else { continue entries }
                    row.statuses[name] = status
                } else if let value = node.nativeValues[name] {
                    row.nativeValues[name] = value
                    row.values[name] = node.values[name]
                } else {
                    continue entries
                }
                row.reads[name] = .batch(slot.index)
            }
            next.rows[item.id] = Entry(slots: item.slots, row: row)
        }
        return next
    }
}
