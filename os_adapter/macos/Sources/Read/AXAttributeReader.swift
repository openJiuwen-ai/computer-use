// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// Query the requested properties within the caller's deadline. Specific
/// properties may require sampling the object's role and state first.
@MainActor enum AXAttributeReader {
    struct API {
        var batch: (AXUIElement, [String]) -> (AXError, CFArray?) = { element, fields in
            var values: CFArray?
            let status = AXUIElementCopyMultipleAttributeValues(element, fields as CFArray, [], &values)
            return (status, values)
        }
        var single: (AXUIElement, String) -> (AXError, CFTypeRef?) = { element, field in
            var value: CFTypeRef?
            let status = AXUIElementCopyAttributeValue(element, field as CFString, &value)
            return (status, value)
        }
    }
    /// Extra relation slots always have an independent fallback. They
    /// must never force a previously supported value batch to fail.
    struct Plan {
        let deferredRange: Bool
        let first: [String]
        var extras: [String]
        var fields: [String] { first + extras }

        init(_ requested: [String], extras: [String], deferRange: Bool) {
            let range = kAXSelectedTextRangeAttribute
            deferredRange = deferRange && requested.contains(range)
            first = deferredRange ? requested.filter { $0 != range } : requested
            self.extras = first.isEmpty ? [] : extras.filter { !requested.contains($0) }
        }
    }
    struct Packet {
        let fields: [String]
        let raw: CFArray
        func matches(_ request: [String]) -> Bool {
            CFArrayGetCount(raw) == request.count && fields.count == request.count
                && zip(fields, request).allSatisfy { $0.utf8.elementsEqual($1.utf8) }
        }
    }

    struct Field {
        let name: String
        let value: CFTypeRef?
        let status: AXError
        let batchIndex: Int?
        let timedOut: Bool

        var batchedRelation: AXRead<AXUIElement>? {
            guard batchIndex != nil, status == .success, let value else { return nil }
            let type = CFGetTypeID(value)
            if type == AXUIElementGetTypeID() { return .value(unsafeDowncast(value, to: AXUIElement.self)) }
            // Live, single-object title slots may report a precise AXError.
            // CFNull and transient errors still require the independent read.
            guard name == kAXTitleUIElementAttribute, type == AXValueGetTypeID() else { return nil }
            let slot = unsafeDowncast(value, to: AXValue.self)
            var error = AXError.failure
            guard AXValueGetType(slot) == .axError, AXValueGetValue(slot, .axError, &error),
                [.noValue, .attributeUnsupported].contains(error)
            else { return nil }
            return .result(error, nil)
        }
    }
    struct Result {
        let status: AXError
        let queried: Bool
        let raw: CFArray?
        let batchFields: [String]
        let fields: [Field]
    }

    static func read(
        _ element: AXUIElement, fields requestedFields: [String], batchOnlyFields: [String] = [], api: API = API(),
        deferStaticTextRange: Bool = false, packet: Packet? = nil,
        withinBudget: () throws -> Bool
    ) throws -> Result {
        let range = kAXSelectedTextRangeAttribute as String
        var plan = Plan(requestedFields, extras: batchOnlyFields, deferRange: deferStaticTextRange)
        let firstFields = plan.first, deferredRange = plan.deferredRange
        var fields = plan.fields
        let queried = try !fields.isEmpty && withinBudget()
        var status: AXError = fields.isEmpty ? .success : .cannotComplete
        var raw: CFArray?
        if queried {
            if let packet, packet.matches(fields) {
                (status, raw) = (.success, packet.raw)
            } else {
                (status, raw) = api.batch(element, fields)
            }
            if plan.extras.last == kAXChildrenAttribute, status != .invalidUIElement, status != .apiDisabled,
                status != .success || raw.map(CFArrayGetCount) != fields.count, try withinBudget()
            {
                plan.extras.removeLast()
                fields = plan.fields
                (status, raw) = api.batch(element, fields)
            }
        }
        let extras = plan.extras
        // Validate the shape before bridging slots. Keep the original array
        // for diagnostics even when the individual getters must take over.
        let values: [AnyObject]? =
            if status == .success, let raw, CFArrayGetCount(raw) == fields.count { raw as [AnyObject] }
            else { nil }
        let fallback =
            queried && values == nil
            && (status == .success || status == .notImplemented || status == .cannotComplete || status == .failure
                || !extras.isEmpty && status == .attributeUnsupported)
        var result = [Field]()
        result.reserveCapacity(fields.count + (deferredRange ? 1 : 0))
        for (index, name) in fields.enumerated() {
            if let values {
                result.append(
                    Field(
                        name: name, value: values[index], status: .success, batchIndex: index,
                        timedOut: false))
            } else if index >= firstFields.count {
                result.append(
                    Field(name: name, value: nil, status: status == .success ? .failure : status, batchIndex: nil,
                          timedOut: false))
            } else if fallback, try withinBudget() {
                let (error, value) = api.single(element, name)
                result.append(
                    Field(
                        name: name, value: error == .success ? value : nil,
                        status: error == .success && value == nil ? .noValue : error, batchIndex: nil, timedOut: false))
            } else {
                result.append(
                    Field(
                        name: name, value: nil, status: status == .success ? .failure : status, batchIndex: index,
                        timedOut: !queried || fallback))
            }
        }
        if deferredRange, status != .invalidUIElement {
            let role = result.first { $0.name == kAXRoleAttribute }?.value as? String
            let focused = result.first { $0.name == kAXFocusedAttribute }?.value as? Bool
            // Some providers invoke control behavior when a passive label's
            // selection range is requested, even when they advertise the field.
            if role != kAXStaticTextRole || focused != false {
                let ready = try withinBudget()
                let (error, value) = ready ? api.single(element, range) : (.cannotComplete, nil)
                result.append(Field(
                    name: range, value: error == .success ? value : nil,
                    status: error == .success && value == nil ? .noValue : error, batchIndex: nil, timedOut: !ready))
            }
        }
        return Result(status: status, queried: queried, raw: raw, batchFields: fields, fields: result)
    }
}
