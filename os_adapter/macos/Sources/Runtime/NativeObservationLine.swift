// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreFoundation
import Foundation

/// Reuse the direct observation body writer for ordinary JSON replies after
/// proving that the original whole-document encoder would admit the values.
enum NativeObservationLine {
    static func encode(
        _ observation: NativeObservationEncoding.Publication, id: Int64, session: String, version: Int,
        maximumBytes: Int = 64 << 20, delta: NativeObservationDelta? = nil
    ) -> Data? {
        let limit = min(maximumBytes, 64 << 20)
        var proof = NativeObservationLineProof(remainingBytes: limit)
        guard proof.accepts(observation, session: session) else { return nil }
        do {
            var prefix = Array("{\"id\":".utf8)
            prefix.append(contentsOf: try JSONSerialization.data(withJSONObject: id, options: .fragmentsAllowed))
            prefix.append(contentsOf: ",\"result\":".utf8)
            let suffix = try JSONSerialization.data(
                withJSONObject: ["session": session, "version": version], options: [.sortedKeys, .fragmentsAllowed])
            var writer = NativeObservationJSON(prefix: prefix, sharedReads: proof.sharedReads)
            // A large unframed reply still uses the original writer. This
            // local fast-path cap does not limit what the driver can send.
            guard var line = try writer.encodeLineBody(observation, maximumSize: limit - suffix.count - 1)
            else { return nil }
            line.append(44)
            line.append(contentsOf: suffix.dropFirst())
            line.append(10)
            let data = Data(line)
            return delta?.encode(
                data, observation: observation, ranges: writer.nodeRanges, id: id, session: session, version: version)
                ?? data
        } catch {
            // The whole-document encoder owns any failure and its original order.
            return nil
        }
    }
}

/// The direct writer handles proven JSON values. The whole-document
/// serializer still owns foreign or unsupported graphs.
private struct NativeObservationLineProof {
    typealias Encoding = NativeObservationEncoding
    typealias Record = Encoding.Record

    private var templates = [ObjectIdentifier: (bytes: Int, expansion: Int)]()
    private var standalone = [ObjectIdentifier: (record: Record, count: Int)]()
    private var issueOrder = [ObjectIdentifier]()
    private var relationOrder = [ObjectIdentifier]()
    private var metadata = [Record]()
    private var valueCosts = [Int]()
    // Both readers enforce 64 MiB. Keep headroom for reader implementation
    // overhead and retain ordinary inline encoding if the estimate is too high.
    private var expansionRemaining = 48 << 20

    var sharedReads: [NativeObservationJSON.SharedRead] {
        var available = expansionRemaining
        var result = [NativeObservationJSON.SharedRead]()
        // Preserve existing relation slots and their priority under a tight budget.
        for identity in relationOrder + issueOrder {
            guard let candidate = standalone[identity], candidate.count >= 3 else { continue }
            let charge: Int?
            if let details = candidate.record["details"] as? [[Any]] {
                charge = relationCost(details)
            } else {
                charge = issueCost(candidate.record)
            }
            guard let charge, charge <= available / candidate.count else { continue }
            available -= charge * candidate.count
            result.append((identity, candidate.record))
        }
        return result
    }

    // A standalone field issue may refer to a native status in metadataValues.
    // Validate through that slot. Batch owners, nested objects and continuations
    // cannot be folded into a shared read. Account for Python repr escaping and
    // the owned Rust record, in addition to the existing value expansion charge.
    private func issueCost(_ record: Record) -> Int? {
        guard record.count == 2, record["complete"] as? Bool == false,
            let issues = record["issues"] as? [Record], issues.count == 1,
            let issue = issues.first, issue.count == 3,
            let reason = issue["reason"] as? String, let detail = issue["detail"] as? String,
            let native = issue["nativeStatus"], let index = Self.marker(native), metadata.indices.contains(index)
        else { return nil }
        let status = metadata[index]
        guard status.count == 2, status["nativeType"] as? String == "record",
            let data = status["data"] as? Record, data.count == 1,
            let fields = data["fields"] as? [[Any]], fields.count == 2
        else { return nil }
        // Quotes and backslashes can double a printable ASCII byte in
        // repr. A control byte may require four characters.
        func charge(_ text: String) -> Int {
            text.utf8.count * (text.utf8.allSatisfy { (32...126).contains($0) } ? 8 : 16)
        }
        var cost = 1024 + charge(reason) + charge(detail)
        for (field, name) in zip(fields, ["detail", "state"]) {
            guard field.count == 2, field[0] as? String == name,
                let item = field[1] as? Record, item.count == 2, item["nativeType"] as? String == "CFString",
                let text = item["data"] as? String
            else { return nil }
            cost += charge(text)
        }
        return cost
    }

    private func relationCost(_ details: [[Any]]) -> Int? {
        // Exact templates have a fixed Boolean/optional ASCII API header,
        // plus ordered typed details. Only scalar pool entries can take this
        // route. In particular, an object reference cannot hide in a value.
        guard details.count >= 2 else { return nil }
        var cost = 1024
        for pair in details {
            guard pair.count == 2, let name = pair[0] as? String, let index = Self.marker(pair[1]),
                metadata.indices.contains(index), Self.isRelationScalar(metadata[index])
            else { return nil }
            cost += 128 + 8 * name.utf8.count + valueCosts[index]
        }
        return cost
    }

    private static func isRelationScalar(_ value: Record) -> Bool {
        guard value.count == 2, let type = value["nativeType"] as? String, let data = value["data"]
        else { return false }
        if type == "CFString" { return data is String }
        if type == "CFBoolean" { return data is Bool }
        guard type.hasPrefix("CFNumber."), let integer = data as? [String: String]
        else { return false }
        return integer.count == 1 && integer["integer"] != nil
    }

    private static func marker(_ value: Any) -> Int? {
        guard let record = value as? Record, record.count == 1 else { return nil }
        return record["metadataValue"] as? Int
    }

    private mutating func chargeExpansion(_ cost: Int) {
        expansionRemaining -= min(cost, expansionRemaining)
    }

    private mutating func chargeMetadata(_ index: Int) {
        chargeExpansion(valueCosts.indices.contains(index) ? valueCosts[index] : expansionRemaining)
    }

    private static func metadataCost(_ record: Record, depth: Int = 0) -> Int {
        // A typed value with a raw or metadata transformation can grow
        // differently in the consumers. Decline pooling on graphs using one.
        guard depth < 32, record.count == 2, let type = record["nativeType"] as? String,
            let data = record["data"]
        else { return 64 << 20 }
        // Only a top-level scalar can occur in a pooled relation read.
        // Inline collection entries charge owned UTF-8 in the Rust reader.
        // Python retains metadataValues by index. Any shared issue that
        // points into a collection accounts for repr separately in issueCost.
        let width = depth == 0 ? 8 : 1
        if let text = data as? String, type == "CFString" { return 64 + width * text.utf8.count }
        if type.hasPrefix("CFNumber.") || type == "CFBoolean" || type == "CFNull" || type == "AXValue.AXError" {
            if let integer = (data as? [String: String])?["integer"] { return 64 + width * integer.utf8.count }
            if data is NSNumber || data is NSNull { return depth == 0 ? 128 : 64 }
        }
        if type == "AXUIElement", let ref = (data as? [String: String])?["ref"] { return 160 + 8 * ref.utf8.count }
        if type == "CFArray", let items = (data as? Record)?["items"] as? [Record] {
            return 64 + items.reduce(0) { min(64 << 20, $0 + metadataCost($1, depth: depth + 1)) }
        }
        if type == "record", let fields = (data as? Record)?["fields"] as? [[Any]] {
            var cost = 64
            var names = Set<String>()
            for pair in fields {
                guard pair.count == 2, let key = pair[0] as? String, names.insert(key).inserted,
                    let value = pair[1] as? Record
                else { return 64 << 20 }
                cost = min(64 << 20, cost + 64 + key.utf8.count + metadataCost(value, depth: depth + 1))
            }
            return cost
        }
        return 64 << 20
    }
    private var remainingBytes: Int

    init(remainingBytes: Int) { self.remainingBytes = remainingBytes }

    private mutating func reserve(_ bytes: Int) -> Bool {
        guard bytes <= remainingBytes else { return false }
        remainingBytes -= bytes
        return true
    }

    mutating func accepts(_ observation: Encoding.Publication, session: String) -> Bool {
        metadata = observation.metadataValues
        valueCosts = metadata.map { Self.metadataCost($0) }
        // Conservative syntax reservations cover the outer envelope and
        // statically written observation, node, property, and batch wrappers.
        guard reserve(256), acceptsString(session), accepts(observation.session), accepts(observation.roots),
            accepts(observation.read), accepts(observation.metadataValues)
        else { return false }
        return observation.nodes.allSatisfy { node in
            guard reserve(128) else { return false }
            if let resource = node.resource { return accepts(resource) }
            guard acceptsString(node.id), node.read.map({ accepts($0) }) != false else { return false }
            return node.properties?.allSatisfy { property in
                switch property {
                case .field(let field):
                    return reserve(64) && acceptsString(field.namespace) && acceptsString(field.name)
                        && field.state.map({ acceptsString($0) }) != false
                        && field.value.map({ accepts($0) }) != false && accepts(field.read)
                case .raw(let value): return reserve(1) && accepts(value)
                case .catalogue: return false
                }
            } != false
        }
    }

    private mutating func accepts(_ value: Encoding.CapturedValue) -> Bool {
        switch value {
        case .record(let record): return accepts(record)
        case .null, .boolean: return reserve(48)
        case .string(let text): return reserve(38) && acceptsString(text)
        // Two numbers (each at most the ordinary number reservation) and
        // the fixed geometry fields, type names, and coordinate metadata.
        case .point, .size: return reserve(2 * 512 + 512)
        }
    }

    private mutating func accepts(_ read: Encoding.Read?) -> Bool {
        switch read {
        case nil: return true
        case .record(let value): return accepts(value)
        case .relationTemplate(let template):
            let id = ObjectIdentifier(template)
            if standalone[id] == nil { relationOrder.append(id) }
            standalone[id, default: (template.record, 0)].count += 1
            return acceptsTemplate(template, record: template.record)
        case .issueTemplate(let template):
            let id = ObjectIdentifier(template)
            if standalone[id] == nil { issueOrder.append(id) }
            standalone[id, default: (template.read, 0)].count += 1
            return acceptsTemplate(template, record: template.read)
        case .batch(let batch):
            guard batch.owner >= 0, batch.position >= 0, reserve(192) else { return false }
            chargeMetadata(batch.owner)
            chargeMetadata(batch.position)
            switch batch.issues {
            case nil: return true
            case .raw(let issues): return accepts(issues)
            case .template(let template): return acceptsTemplate(template, record: template.read)
            }
        case .acquiredBatch, .acquiredRelation: return false
        }
    }

    private mutating func acceptsTemplate(_ template: AnyObject, record: Record) -> Bool {
        let id = ObjectIdentifier(template)
        if let cost = templates[id] {
            chargeExpansion(cost.expansion)
            return reserve(cost.bytes)
        }
        let before = remainingBytes
        let beforeExpansion = expansionRemaining
        guard accepts(record) else { return false }
        templates[id] = (before - remainingBytes, beforeExpansion - expansionRemaining)
        return true
    }

    private mutating func accepts(_ value: Any, remaining: Int = 128) -> Bool {
        guard remaining > 0 else { return false }
        let type = Swift.type(of: value)
        if type == String.self, let text = value as? String { return acceptsString(text) }
        if type == Int.self { return reserve(21) }
        if type == Bool.self { return reserve(5) }
        if type == Double.self, let number = value as? Double { return number.isFinite && reserve(512) }
        if type is AnyClass {
            if let number = value as? NSNumber { return acceptsNumber(number) }
            if let text = value as? NSString {
                return Self.validUTF16(text as CFString) && acceptsString(text as String)
            }
            return value is NSNull && reserve(4)
        }
        // Try only Swift value containers. Do not bridge a foreign graph to
        // discover its shape, and stop before deeply nested recursion.
        if let record = value as? Record {
            if let index = Self.marker(record) { chargeMetadata(index) }
            return reserve(2 * record.count + 2)
                && record.allSatisfy { acceptsString($0.key) && accepts($0.value, remaining: remaining - 1) }
        }
        if let items = value as? [Any] {
            return reserve(items.count + 2) && items.allSatisfy { accepts($0, remaining: remaining - 1) }
        }
        guard let number = value as? NSNumber else { return false }
        return acceptsNumber(number)
    }

    private mutating func acceptsNumber(_ number: NSNumber) -> Bool {
        guard number.doubleValue.isFinite else { return false }
        if CFGetTypeID(number) == CFBooleanGetTypeID() { return reserve(5) }
        switch UInt8(bitPattern: number.objCType.pointee) {
        case 99, 115, 105, 108, 113, 67, 83, 73, 76, 81: return reserve(21)
        default: return reserve(512)
        }
    }

    private mutating func acceptsString(_ text: String) -> Bool {
        guard reserve(text.utf8.count + 2), text.isContiguousUTF8 || Self.validUTF16(text as CFString) else {
            return false
        }
        // JSON escaping can expand one control byte to six bytes and a
        // four-byte scalar to two six-byte surrogate escapes.
        let extra = text.utf8.reduce(into: 0) { size, byte in
            switch byte {
            case 0..<32: size += 5
            case 34, 47, 92: size += 1
            case 128...255: size += 2
            default: break
            }
        }
        return reserve(extra)
    }

    private static func validUTF16(_ text: CFString) -> Bool {
        let count = CFStringGetLength(text)
        return CFStringGetBytes(text, CFRange(location: 0, length: count), CFStringBuiltInEncodings.UTF8.rawValue,
                                0, false, nil, 0, nil) == count
    }
}
