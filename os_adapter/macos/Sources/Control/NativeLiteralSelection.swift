// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// A literal selection is an operation on one retained editor. It does not
/// activate the editor, post keys, write text, or follow the current responder.
@MainActor enum NativeLiteralSelection {
    @MainActor struct Request {
        let value: String
        let range: NSRange

        init(_ parameters: [String: Any]) throws {
            let fields = try object(parameters, keys: ["text", "expectedValue"])
            value = try string(fields["expectedValue"], label: "expectedValue", nonempty: false)
            let text = try string(fields["text"], label: "text", nonempty: false)
            let source = value as NSString
            // A backwards search also detects overlapping matches. NSRange
            // uses the same UTF-16 coordinates as AXSelectedTextRange.
            range = source.range(of: text, options: .literal)
            guard !text.isEmpty, range.location != NSNotFound,
                range == source.range(of: text, options: [.literal, .backwards])
            else {
                throw DriverError("selectText needs one exact occurrence", code: .invalidRequest)
            }
        }

        func matches(_ field: (String) -> AXRead<CFTypeRef>) -> Bool {
            // Swift String equality normalizes composed characters. Selection
            // offsets can differ even when two strings compare equal.
            guard NativeDocumentTextEdit.unmarked(field),
                let current = field(kAXValueAttribute).value as? String,
                current.utf16.elementsEqual(value.utf16)
            else { return false }
            if let raw = field(kAXNumberOfCharactersAttribute).value {
                return NativeTextSelection.characterCount(raw) == value.utf16.count
            }
            return true
        }

        func confirmed(_ field: (String) -> AXRead<CFTypeRef>) -> Bool {
            guard matches(field),
                let selection = NativeTextSelection.readRanges(textUTF16Count: value.utf16.count, field)
            else { return false }
            return selection.contiguous && selection.location == range.location && selection.length == range.length
        }
    }

    static func route(_ context: NativeRouteContext) throws -> SelectedNativeRoute {
        let contract = context.resolved.contract, op = context.operation
        guard context.command.kind == "native_text_edit", op.intent == "selectText",
            contract.actuator == nil, contract.receiver == nil, contract.within.isEmpty,
            let node = contract.node, node == op.target["node"] as? String,
            !(context.command.target["capture"] is String)
        else { throw DriverError("literal selection contract mismatch", code: .invalidRequest) }

        let request = try Request(op.request.parameters)
        let unit = try context.access.units.selectedTextUnit(
            context.resolved.binding.unit, actuator: nil, receiver: nil)
        let boundary = context.boundary, receipt = context.receipt
        return .dispatch {
            try BackgroundTarget(unit.application).validate(input: true)
            let element = unit.element
            var range = CFRange(location: request.range.location, length: request.range.length)
            guard let selection = AXValueCreate(.cfRange, &range) else {
                throw DriverError("cannot encode selection", code: .inputUnavailable)
            }
            let status = try NativeSelectionSetter.set(
                element, attribute: kAXSelectedTextRangeAttribute, value: selection,
                check: {
                    try boundary.checkConditions()
                    guard request.matches({ AXAccess.read(element, $0) }) else {
                        throw DriverError("original text changed or cannot be verified", code: .inputUnavailable)
                    }
                }, onDispatch: boundary.markDispatchCheckingReceiver)
            guard status == .success else {
                throw DriverError(
                    "selection returned AX error \(status.rawValue); effect unknown, not retried",
                    code: .executionUnknown, effect: .possible)
            }
            receipt.recordAccepted()
            receipt.dispatch = "dispatched"
            guard request.confirmed({ AXAccess.read(element, $0) }) else {
                throw DriverError(
                    "selection was sent but the exact range could not be confirmed; not retried",
                    code: .executionUnknown, effect: .possible)
            }
            receipt.confirmation = "confirmed"
            receipt.detail = "Confirmed the requested selection in the original element."
            return false
        }
    }
}
