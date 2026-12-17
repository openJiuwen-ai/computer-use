// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePasteRangeTests: XCTestCase {
    private final class Document {
        var count = 70_000
        var caret = 37_000
        var length = 0
        var marked = false
        var protected = false
        var sharedLength: Int?
        var reads = [CFRange]()
        var raw: ((CFRange) -> CFString?)?
        var result: String?
        var duringRead: (() -> Void)?

        func field(_ name: String) -> AXRead<CFTypeRef> {
            func range(_ start: Int, _ length: Int) -> AXRead<CFTypeRef> {
                var value = CFRange(location: start, length: length)
                return .value(AXValueCreate(.cfRange, &value)!)
            }
            switch name {
            case kAXRoleAttribute: return .value(kAXTextAreaRole as CFString)
            case "AXProtectedContent": return .value(protected ? kCFBooleanTrue : kCFBooleanFalse)
            case "AXTextInputMarkedRange" where marked: return range(caret, 1)
            case kAXNumberOfCharactersAttribute: return .value(NSNumber(value: count))
            case kAXSelectedTextRangeAttribute: return range(caret, length)
            case kAXSharedCharacterRangeAttribute: return range(0, sharedLength ?? count)
            case kAXValueAttribute: XCTFail("large editor copied as a full value")
            default: break
            }
            return .unsupported
        }

        func read(_ range: CFRange) -> CFTypeRef? {
            reads.append(range)
            duringRead?()
            if let raw { return raw(range) }
            return result as CFString?
        }

        @MainActor func sample(_ text: String = "Parcel") -> NativeTextPasteObservation.Change? {
            NativeTextPasteObservation.baseline(
                text, isEditor: { true }, field: field, writable: { _ in .value(true) }, readRange: read)
        }
    }

    func testObservedInsertionInOriginalLargeEditorDoesNotNeedTheWholeBuffer() throws {
        let input = Document()
        input.result = String(repeating: "a", count: 64)
        let change = try XCTUnwrap(input.sample())
        XCTAssertEqual(input.reads.count, 1)
        XCTAssertEqual(input.reads.first?.location, 36_968)
        XCTAssertEqual(input.reads.first?.length, 64)
        let half = String(repeating: "a", count: 32)
        XCTAssertEqual(change.value, half + "Parcel" + half)
        XCTAssertEqual(change.caret, 37_006)
        let caret = NativeTextSelection(count: 70_006, location: 37_006, length: 0)
        XCTAssertTrue(change.matches(half + "Parcel" + half, selection: caret))
        XCTAssertFalse(change.matches(half + "Parcel" + half, selection: .init(count: 70, location: 38, length: 0)))
    }

    func testInsertionWindowAtEitherDocumentEndPreservesTheDocumentCaret() throws {
        for offset in [0, 2, 69_998, 70_000] {
            let input = Document()
            input.caret = offset
            let left = String(repeating: "a", count: min(32, offset))
            let right = String(repeating: "z", count: min(32, 70_000 - offset))
            let payload = "文🚀e\u{301}"
            input.result = left + right
            let change = try XCTUnwrap(input.sample(payload))
            XCTAssertEqual(change.evidence, .editedRange)
            XCTAssertEqual(change.range?.location, max(0, offset - 32))
            XCTAssertEqual(change.range?.length, left.utf16.count + 5 + right.utf16.count)
            input.count += 5
            input.caret += 5
            input.result = left + payload + right
            XCTAssertTrue(NativeTextPasteObservation.observed(
                change, field: input.field, sameWindow: { true }, readRange: input.read))
            XCTAssertEqual(input.reads.count, 2)
            XCTAssertEqual(input.reads.last?.length, change.range?.length)
            input.result = left + "文🚀éx" + right
            XCTAssertFalse(NativeTextPasteObservation.observed(
                change, field: input.field, sameWindow: { true }, readRange: input.read))
        }
    }

    func testLargeDocumentContextCanEndBetweenUTF16SurrogatesOutsideTheEdit() throws {
        for (splitLeft, splitRight, previous) in [(true, false, ""), (false, true, ""), (true, true, ""),
                                                (true, true, "code"), (false, false, "code")] {
            let input = Document()
            let padding = String(repeating: "x", count: 31)
            let left = (splitLeft ? "🚀" : "aa") + padding
            let right = padding + (splitRight ? "🍃" : "zz")
            let start = input.caret - left.utf16.count
            input.length = previous.utf16.count
            var body = Array((left + previous + right).utf16)
            input.raw = { range in
                let offset = range.location - start
                guard offset >= 0, offset + range.length <= body.count else { return nil }
                return CFStringCreateWithCharacters(nil, Array(body[offset..<(offset + range.length)]), range.length)
            }
            guard let edit = input.sample() else {
                XCTFail("A pair split outside the requested edit should allow a shorter context")
                continue
            }
            let leftCount = splitLeft ? 31 : 32
            let rightCount = splitRight ? 31 : 32
            XCTAssertEqual(edit.range?.location, input.caret - leftCount)
            XCTAssertEqual(edit.range?.length, leftCount + 6 + rightCount)
            XCTAssertEqual(edit.caret, input.caret + 6)
            XCTAssertEqual(edit.evidence, .editedRange)
            body = Array((left + "Parcel" + right).utf16)
            input.count += 6 - input.length
            input.caret += 6
            input.length = 0
            XCTAssertTrue(NativeTextPasteObservation.observed(
                edit, field: input.field, sameWindow: { true }, readRange: input.read))
            body[2] = 0x79
            XCTAssertFalse(NativeTextPasteObservation.observed(
                edit, field: input.field, sameWindow: { true }, readRange: input.read))
        }
    }

    func testInitialContextDoesNotRepairInvalidInteriorOrDocumentEndpoints() {
        let input = Document()
        func validate(_ offset: Int, bad: Int, surrogate: UInt16) {
            input.caret = offset
            input.raw = { range in
                var units = [UInt16](repeating: 65, count: range.length)
                units[bad] = surrogate
                return CFStringCreateWithCharacters(nil, units, units.count)
            }
            XCTAssertNil(input.sample())
        }
        validate(0, bad: 0, surrogate: 0xdc00)
        validate(input.count, bad: 31, surrogate: 0xd800)
        validate(500, bad: 1, surrogate: 0xdc00)
        validate(500, bad: 32, surrogate: 0xd800)
        validate(500, bad: 63, surrogate: 0xdc00)
    }

    func testSliceMustNotAcceptInvalidUtf16OrGuessTheMissingExtent() {
        func decode(_ units: [UniChar], length: Int? = nil) -> String? {
            let raw = CFStringCreateWithCharacters(nil, units, units.count)
            return NativeTextPasteObservation.decode(
                raw, range: .init(location: 0, length: length ?? units.count))?.value
        }
        XCTAssertEqual(decode([0xd83d, 0xde80]), "🚀")
        XCTAssertEqual(decode([65, 0xfffd, 66]), "A\u{fffd}B")
        XCTAssertNil(decode([0xdc00, 65]))
        XCTAssertNil(decode([65, 0xd800]))
        XCTAssertNil(decode([65, 0xd800, 66]))
        XCTAssertNil(decode([65, 0xdc00, 66]))
        XCTAssertNil(decode([65], length: 3))
        XCTAssertNil(NativeTextPasteObservation.decode(kCFBooleanTrue, range: .init(location: 0, length: 1)))
    }

    func testPartialEvidenceDoesNotConfirmBusinessCompletionOrHideLateCancellation() throws {
        for result in [PasteboardTransaction.RestoreResult.restored, .unchanged, .ownershipLost, .failed] {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            receipt.recordAccepted()
            receipt.recordAccepted()
            receipt.dispatch = "unknown"
            receipt.recordClipboardRestore(result, observed: .editedRange, mainKeyPosted: true)
            XCTAssertNotEqual(receipt.confirmation, "confirmed")
            receipt.recordFailure(CancellationError())
            XCTAssertEqual(receipt.dispatch, "partial")
            XCTAssertNil(receipt.retryReason)
            let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
            XCTAssertTrue(detail.contains("surrounding characters and caret matched"))
            XCTAssertEqual(detail.contains("may have read different content"), result == .ownershipLost)
            XCTAssertEqual(receipt.cleanup, result == .failed ? "failed" : "complete")
        }
        let modifier = NativeExecutionReceipt(target: [:], onEffect: {})
        modifier.recordAccepted()
        modifier.recordClipboardRestore(.ownershipLost, observed: .editedRange, mainKeyPosted: false)
        let detail = try XCTUnwrap(modifier.wire["detail"] as? String)
        XCTAssertFalse(detail.contains("matched"))
        XCTAssertTrue(detail.contains("The paste command was not sent."))
    }

    func testNoRangeInferenceWithMissingOrConflictingLocalEvidence() throws {
        for kind in ["wideSelection", "secure", "marked", "split", "moved", "missing", "short", "oversize"] {
            let input = Document()
            input.length = kind == "wideSelection" ? 4097 : 0
            input.protected = kind == "secure"
            input.marked = kind == "marked"
            input.sharedLength = kind == "split" ? 100 : nil
            input.result = kind == "missing" ? nil : String(repeating: "a", count: kind == "short" ? 62 : 64)
            input.duringRead = { [weak input] in if kind == "moved" { input?.caret += 1 } }
            XCTAssertNil(input.sample(kind == "oversize" ? String(repeating: "x", count: 4097) : "text"), kind)
            XCTAssertEqual(input.reads.count, ["missing", "moved", "short"].contains(kind) ? 1 : 0, kind)
        }
        for kind in ["length", "window", "moved", "secure", "marked", "split", "missing", "context", "changedWindow"] {
            let input = Document()
            input.result = String(repeating: "a", count: 64)
            let change = try XCTUnwrap(input.sample())
            input.count += kind == "length" ? 8 : 6
            input.caret += 6
            input.protected = kind == "secure"
            input.marked = kind == "marked"
            input.sharedLength = kind == "split" ? 100 : nil
            input.result = kind == "missing" ? nil : change.value
            if kind == "context" { input.result = "b" + change.value.dropFirst() }
            var stillOriginal = kind != "window"
            input.duringRead = { [weak input] in
                if kind == "moved" { input?.caret += 1 }
                if kind == "changedWindow" { stillOriginal = false }
            }
            XCTAssertFalse(NativeTextPasteObservation.observed(
                change, field: input.field, sameWindow: { stillOriginal }, readRange: input.read), kind)
            XCTAssertEqual(input.reads.count, ["length", "window", "secure", "split"].contains(kind) ? 1 : 2, kind)
        }
    }

    func testASelectedRunCanBeCheckedWithoutCopyingTheRestOfALargeDocument() throws {
        for (offset, old) in [(0, "ab"), (6, "beta"), (37_000, "ABCDEF"), (69_996, "🚀e\u{301}")] {
            let input = Document()
            input.caret = offset
            input.length = old.utf16.count
            let left = String(repeating: "l", count: min(32, offset))
            let right = String(repeating: "r", count: min(32, input.count - offset - input.length))
            let expectedCount = input.count - input.length + 6
            input.result = left + old + right
            let change = try XCTUnwrap(input.sample())
            XCTAssertEqual(input.reads.first?.location, offset - left.utf16.count)
            XCTAssertEqual(input.reads.first?.length, left.utf16.count + input.length + right.utf16.count)
            XCTAssertEqual(change.count, expectedCount)
            XCTAssertEqual(change.caret, offset + 6)
            XCTAssertEqual(change.range?.length, left.utf16.count + 6 + right.utf16.count)

            input.count = expectedCount
            input.caret += 6
            input.length = 0
            XCTAssertFalse(NativeTextPasteObservation.observed(
                change, field: input.field, sameWindow: { true }, readRange: input.read))
            input.result = left + "Parcel" + right
            XCTAssertTrue(NativeTextPasteObservation.observed(
                change, field: input.field, sameWindow: { true }, readRange: input.read))
            input.length = 1
            XCTAssertFalse(NativeTextPasteObservation.observed(
                change, field: input.field, sameWindow: { true }, readRange: input.read))
        }
    }

    func testRefreshingASelectionCannotProveAnUnchangedPasteOrATornSample() {
        for kind in ["same", "moving", "short"] {
            let input = Document()
            input.length = 6
            let edge = String(repeating: "x", count: 32)
            input.result = edge + (kind == "same" ? "Parcel" : kind == "short" ? "abc" : "oldest") + edge
            input.duringRead = { [weak input] in if kind == "moving" { input?.length = 0 } }
            XCTAssertNil(input.sample(), kind)
            XCTAssertEqual(input.reads.count, 1)
        }
    }
}
