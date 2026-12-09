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
    struct Field {
        let name: String
        let value: CFTypeRef?
        let status: AXError
        let batchIndex: Int?
        let timedOut: Bool

        var batchedElement: AXUIElement? {
            guard batchIndex != nil, status == .success, let value, CFGetTypeID(value) == AXUIElementGetTypeID()
            else { return nil }
            return unsafeDowncast(value, to: AXUIElement.self)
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
        deferStaticTextRange: Bool = false,
        withinBudget: () throws -> Bool
    ) throws -> Result {
        let range = kAXSelectedTextRangeAttribute as String
        let deferredRange = deferStaticTextRange && requestedFields.contains(range)
        let firstFields = deferredRange ? requestedFields.filter { $0 != range } : requestedFields
        // Opportunistic relation slots share an existing batch. The relation
        // reader owns their independent fallback when no typed value arrives.
        let extras = firstFields.isEmpty ? [] : batchOnlyFields.filter { !requestedFields.contains($0) }
        let fields = firstFields + extras
        let queried = try !fields.isEmpty && withinBudget()
        let (status, raw) =
            fields.isEmpty
            ? (AXError.success, nil as CFArray?) : queried ? api.batch(element, fields) : (.cannotComplete, nil)
        let values = raw as? [Any]
        let validBatch = status == .success && values?.count == fields.count
        let fallback =
            queried && !validBatch
            && (status == .success || status == .notImplemented || status == .cannotComplete || status == .failure
                || !extras.isEmpty && status == .attributeUnsupported)
        var result = [Field]()
        for (index, name) in fields.enumerated() {
            if validBatch {
                result.append(
                    Field(
                        name: name, value: values![index] as CFTypeRef, status: .success, batchIndex: index,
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
