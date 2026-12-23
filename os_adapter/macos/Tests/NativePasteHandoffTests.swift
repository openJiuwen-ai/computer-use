// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePasteHandoffTests: XCTestCase {
    /// The old preconditionChanged path took a fresh snapshot and briefly
    /// replaced the user's newer copy in the second attempt of the same call.
    func testCopyDuringPreparationRetiresOnlyTheClipboardRoute() async throws {
        for install in [false, true] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("original", forType: .string))
            let payload = "ordinary paste"
            let intent = try NativeIntent(["kind": "paste", "parameters": ["text": payload]], mode: "write")
            let operation = NativeOperation(
                timeoutMs: 1500, writable: true, intent: intent, target: [:], release: {}, cancelActive: {})
            defer { _ = operation.finish() }
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            let transaction = try PasteboardTransaction(board)
            if install { try transaction.install(payload) }
            board.clearContents()
            XCTAssertTrue(board.setString("user copy", forType: .string))
            let generation = board.changeCount
            do {
                if install { try transaction.validateOwnership() } else { try transaction.install(payload) }
                XCTFail("an intervening copy must not be overwritten")
            } catch {
                let cleanup = await transaction.finish(.unposted)
                XCTAssertEqual(cleanup, install ? .ownershipLost : .notUsed)
                receipt.recordClipboardRestore(cleanup, mainKeyPosted: false)
                BuildNativeFailureReceiptPass.run(
                    error, kind: "clipboard_paste", foreground: false, id: "paste", op: operation, receipt: receipt)
            }
            XCTAssertEqual(receipt.errorCode, .inputUnavailable)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertEqual(receipt.cleanup, "complete")
            XCTAssertEqual(receipt.retryReason, "routeUnavailable")
            XCTAssertTrue(operation.clipboardInterrupted)
            XCTAssertEqual(board.changeCount, generation)
            XCTAssertEqual(board.string(forType: .string), "user copy")
        }
    }

    func testForegroundHandoffPrecedesTemporaryPublication() async throws {
        for change in ["none", "cancel", "copy"] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("original", forType: .string))
            let generation = board.changeCount
            let transaction = try PasteboardTransaction(board)
            let firstDown = Input.FirstKeyDown()
            var attempts = 0
            do {
                try await firstDown.run {
                    try await transaction.publishAfterHandoff(
                        "task",
                        handoff: {
                            XCTAssertEqual(board.changeCount, generation)
                            XCTAssertEqual(board.string(forType: .string), "original")
                            if change == "cancel" { throw CancellationError() }
                            if change == "copy" {
                                board.clearContents()
                                XCTAssertTrue(board.setString("new", forType: .string))
                            }
                        }, didMutate: { attempts += 1 })
                }
                XCTAssertEqual(change, "none")
                XCTAssertNoThrow(try transaction.validateOwnership())
            } catch is CancellationError { XCTAssertEqual(change, "cancel") } catch is PasteboardTransaction
                .OwnershipChanged
            { XCTAssertEqual(change, "copy") }
            try await firstDown.run { XCTFail("no repeated publication") }
            XCTAssertEqual(attempts, change == "none" ? 1 : 0)
            let result = await transaction.finish(.unposted)
            XCTAssertEqual(result, change == "none" ? .restored : .notUsed)
            XCTAssertEqual(board.string(forType: .string), change == "copy" ? "new" : "original")
        }
    }

    func testLostOwnershipAfterDispatchDoesNotConfirmConsumption() throws {
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        receipt.recordAccepted()
        receipt.dispatch = "dispatched"
        receipt.recordClipboardRestore(.ownershipLost, mainKeyPosted: true)
        let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
        XCTAssertTrue(detail.contains("different content"))
        XCTAssertEqual(receipt.confirmation, "unavailable")
        XCTAssertNil(receipt.retryReason)
        XCTAssertEqual(receipt.cleanup, "complete")
    }

    func testCopyBeforeReleaseCannotDelayAnExactLocalEditOrEraseLaterEvidence() async throws {
        for alreadyEdited in [true, false] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("old", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("task")
            board.clearContents()
            XCTAssertTrue(board.setString("user", forType: .string))
            let generation = board.changeCount
            var reads = 0
            transaction.finishAtRelease {
                reads += 1
                XCTAssertEqual(RequestDiagnostics.observationBudget?.boundsAXReads, true)
                return alreadyEdited
            }
            XCTAssertEqual(reads, 1)
            XCTAssertEqual(transaction.editObserved, alreadyEdited)
            let result = await transaction.finish(.scopedChordCompleted) {
                reads += 1
                XCTAssertFalse(alreadyEdited, "the exact edit at release already ended the handoff")
                return true
            }
            XCTAssertEqual(result, .ownershipLost)
            XCTAssertEqual(reads, alreadyEdited ? 1 : 2)
            XCTAssertTrue(transaction.editObserved)
            XCTAssertEqual(board.changeCount, generation)
            XCTAssertEqual(board.string(forType: .string), "user")
        }
    }

    func testLaterCopyKeepsWarningAndAnyObservedEditWithoutConfirmingConsumption() async throws {
        for matches in [false, true] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("old", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("task")
            board.clearContents()
            XCTAssertTrue(board.setString("later", forType: .string))
            let generation = board.changeCount
            var reads = 0
            let outcome = await transaction.finish(.scopedChordCompleted) {
                reads += 1
                XCTAssertEqual(RequestDiagnostics.observationBudget?.boundsAXReads, true)
                return matches
            }
            XCTAssertEqual(reads, 1)
            XCTAssertEqual(outcome, .ownershipLost)
            XCTAssertEqual(transaction.editObserved, matches)
            XCTAssertEqual(board.changeCount, generation)
            XCTAssertEqual(board.string(forType: .string), "later")
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            receipt.recordAccepted()
            receipt.dispatch = "dispatched"
            receipt.recordClipboardRestore(outcome, observed: transaction.editObserved ? .wholeValue : nil, mainKeyPosted: true)
            let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
            XCTAssertTrue(detail.contains("different content"))
            XCTAssertEqual(detail.contains("expected edit and caret"), matches)
            XCTAssertEqual(receipt.confirmation, "unavailable")
            XCTAssertEqual(receipt.dispatch, "dispatched")
            XCTAssertNil(receipt.retryReason)
        }
    }

    func testFailedClipboardRestoreKeepsDispatchedEditEvidence() throws {
        for matches in [false, true] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("old", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("task")
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            receipt.recordAccepted()
            let outcome = transaction.restore(writeItems: { _ in false })
            XCTAssertEqual(outcome, .failed)
            receipt.recordClipboardRestore(outcome, observed: matches ? .wholeValue : nil, mainKeyPosted: true)
            CompleteNativeDispatchPass.run(alreadySatisfied: false, receipt: receipt)
            XCTAssertEqual(receipt.dispatch, "dispatched")
            XCTAssertEqual(receipt.cleanup, "failed")
            // The SDK only carries a native failure's detail to the caller
            // when the receipt includes the corresponding error code.
            XCTAssertEqual(receipt.errorCode, .executionUnknown)
            let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
            XCTAssertTrue(detail.contains("Clipboard restoration failed"))
            XCTAssertEqual(detail.contains("expected edit and caret"), matches)
            XCTAssertEqual(receipt.confirmation, "unavailable")
            XCTAssertNil(receipt.retryReason)
            receipt.recordFailure(DriverError("original failure", code: .permissionRequired))
            XCTAssertEqual(receipt.errorCode, .permissionRequired)
            XCTAssertEqual(receipt.dispatch, "dispatched")
            XCTAssertEqual(receipt.cleanup, "failed")
        }
    }

    func testReceiverChangeWithoutClipboardConflictStillAllowsReinspection() throws {
        let intent = try NativeIntent(["kind": "paste", "parameters": ["text": "plain text"]], mode: "write")
        let operation = NativeOperation(
            timeoutMs: 1500, writable: true, intent: intent, target: [:], release: {}, cancelActive: {})
        defer { _ = operation.finish() }
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        receipt.recordClipboardRestore(.restored, mainKeyPosted: false)
        BuildNativeFailureReceiptPass.run(
            DriverError("endpoint changed", code: .inputUnavailable), kind: "clipboard_paste", foreground: false,
            id: "paste", op: operation, receipt: receipt)
        XCTAssertEqual(receipt.retryReason, "preconditionChanged")
        XCTAssertFalse(operation.clipboardInterrupted)
    }

    func testHandoffActivityRecordsOwnershipButNoClipboardContents() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let original = "example-user-contents"
        let pending = "example-temporary-contents"
        XCTAssertTrue(board.setString(original, forType: .string))
        let initial = board.changeCount
        var records = [[String: Any]]()
        let activity = NativeInputActivity(
            operation: "operation", step: 1, command: "clipboard_paste", intent: "paste", target: [:],
            globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] }, emit: { records.append($0) })
        try await NativeInputActivity.$current.withValue(activity) {
            let transaction = try PasteboardTransaction(board)
            try transaction.install(pending)
            let temporary = board.changeCount
            let result = await transaction.finish(.unposted)
            XCTAssertEqual(result, .restored)
            activity.recordClipboardRestoration(result)
            let handoff = try XCTUnwrap(records.first { $0["phase"] as? String == "clipboardHandoff" })
            XCTAssertEqual(handoff["originalGeneration"] as? Int, initial)
            XCTAssertEqual(handoff["temporaryGeneration"] as? Int, temporary)
            XCTAssertEqual(handoff["lastObservedGeneration"] as? Int, board.changeCount)
            XCTAssertEqual(handoff["consumption"] as? String, "notSent")
            let interval = try XCTUnwrap(handoff["ownershipIntervalMs"] as? Double)
            XCTAssertGreaterThanOrEqual(interval, try XCTUnwrap(handoff["handoffIntervalMs"] as? Double))
        }
        let impact = activity.finish(dispatch: "notDispatched", cleanup: "complete")
        XCTAssertEqual(impact["clipboardRestoration"] as? String, "restored")
        XCTAssertFalse(String(describing: records).contains(original))
        XCTAssertFalse(String(describing: records).contains(pending))
    }

    func testInterruptedLocalPasteCanInspectTheRecordedEditOnceWithinTheRemainingCleanupBudget() {
        for mode in ["edited", "delayed", "modifier", "observed", "external", "connected", "changed", "failed", "expired"] {
            let lifetime = RequestLifetime()
            if mode != "connected" { lifetime.inputClosed {} }
            let now = ProcessInfo.processInfo.systemUptime
            let deadline = mode == "expired" ? now : now + 2
            let restore: PasteboardTransaction.RestoreResult = mode == "changed" ? .ownershipLost
                : mode == "failed" ? .failed : .restored
            var probes = 0
            let observed = RequestDiagnostics.$lifetime.withValue(lifetime) {
                RequestDiagnostics.$deadline.withValue(deadline) {
                    NativeTextPasteObservation.observedBeforeReturn(
                        alreadyObserved: mode == "observed", mainKeyPosted: mode != "modifier",
                        restoration: restore, borrowed: mode != "external"
                    ) {
                        probes += 1
                        let budget = RequestDiagnostics.observationBudget
                        XCTAssertEqual(budget?.boundsAXReads, true)
                        XCTAssertLessThanOrEqual(budget?.collectionDeadline ?? .infinity,
                                                 ProcessInfo.processInfo.systemUptime + 0.05)
                        return mode == "edited"
                    }
                }
            }
            XCTAssertEqual(probes, mode == "edited" || mode == "delayed" ? 1 : 0, mode)
            XCTAssertEqual(observed, mode == "edited" || mode == "observed", mode)
            XCTAssertNil(RequestDiagnostics.observationBudget)
        }
    }

    func testOnlyAnActualUTF16EditAndItsCaretMatchTheExpectedPaste() throws {
        let original = "🦉 before after"
        let old = NativeTextSelection(count: original.utf16.count, location: 3, length: 6)
        let change = try XCTUnwrap(NativeTextPasteObservation.Change(before: original, selection: old, text: "é😀"))
        let result = "🦉 é😀 after"
        let caret = NativeTextSelection(count: result.utf16.count, location: 7, length: 0)
        XCTAssertTrue(change.matches(result, selection: caret))
        XCTAssertFalse(change.matches("🦉 é😀 after", selection: caret))
        XCTAssertFalse(change.matches("🦉 é😀 other", selection: caret))
        XCTAssertFalse(change.matches(result, selection: old))
        XCTAssertNil(NativeTextPasteObservation.Change(before: original, selection: old, text: "before"))
        let split = NativeTextSelection(count: original.utf16.count, location: 1, length: 0)
        XCTAssertNil(NativeTextPasteObservation.Change(before: original, selection: split, text: "unstable"))
        let multiple = NativeTextSelection(count: original.utf16.count, location: 0, length: 0, contiguous: false)
        XCTAssertNil(NativeTextPasteObservation.Change(before: original, selection: multiple, text: "unsupported"))
    }

    func testOptionalPasteBaselineUsesOneBudgetAndReadsSelectionAfterValue() throws {
        var readValue = false
        let change = try XCTUnwrap(
            NativeTextPasteObservation.baseline(
                "X",
                isEditor: { _ in
                    let budget = RequestDiagnostics.observationBudget
                    XCTAssertTrue(budget?.boundsAXReads == true)
                    let now = ProcessInfo.processInfo.systemUptime
                    XCTAssertLessThanOrEqual(budget?.collectionDeadline ?? .infinity, now + 0.1)
                    return true
                },
                field: { field in
                    switch field {
                    case kAXRoleAttribute: return .value(kAXTextAreaRole as CFString)
                    case kAXNumberOfCharactersAttribute: return .value(NSNumber(value: 3))
                    case kAXValueAttribute:
                        readValue = true
                        return .value("abc" as CFString)
                    case kAXSelectedTextRangeAttribute:
                        var range = CFRange(location: readValue ? 2 : 0, length: 0)
                        return .value(AXValueCreate(.cfRange, &range)!)
                    default: return .unsupported
                    }
                }))
        XCTAssertNil(RequestDiagnostics.observationBudget)
        XCTAssertEqual(change.value, "abXc")
        XCTAssertEqual(change.caret, 3)
    }

    func testOnlyAnObservedFieldEditNeedsALayoutCheckAfterClipboardRelease() {
        for edit in [nil, NativeTextPasteObservation.Evidence.wholeValue, .editedRange] {
            for posted in [true, false] {
                for scope in [nil, NativeTextPasteObservation.EditorScope.document, .field] {
                    let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                    receipt.recordClipboardRestore(.restored, observed: edit, mainKeyPosted: posted, scope: scope)
                    XCTAssertEqual(
                        receipt.wire["observeWindowLayout"] as? Bool == true, posted && edit != nil && scope == .field)
                    XCTAssertEqual(receipt.confirmation == "confirmed", posted && edit == .wholeValue)
                }
            }
        }
    }

    func testDirectPasteEvidenceBelongsToTheOriginalProcessAndWindow() throws {
        let window = AXUIElementCreateApplication(3101)
        let editor = AXUIElementCreateApplication(3102)
        let sibling = AXUIElementCreateApplication(3103)
        func scope(
            _ focused: Bool, owner: AXUIElement, pid: pid_t = 3100, document: Bool = false,
            role: String = kAXTextAreaRole
        ) throws -> NativeTextPasteObservation.EditorScope? {
            var query = NativeKeyboardTitleActivation.Query()
            query.actualPID = { _ in pid }
            query.string = { _, _ in role }
            query.children = { _ in [] }
            query.element = { node, attribute in
                guard CFEqual(node, editor) else { return nil }
                if attribute == kAXParentAttribute && document { return window }
                return attribute == kAXWindowAttribute ? owner : nil
            }
            return try NativeTextPasteObservation.editorScope(
                editor, role: role, in: window, pid: 3100, directlyFocused: focused, query: query)
        }
        XCTAssertEqual(try scope(true, owner: window), .field)
        XCTAssertEqual(try scope(true, owner: window, document: true), .document)
        XCTAssertEqual(try scope(false, owner: window, document: true), .document)
        XCTAssertNil(try scope(false, owner: window))
        // A form field can be a direct child of the window. Its feedback
        // must not depend on whether there is a surrounding layout group.
        for role in [kAXTextFieldRole, kAXComboBoxRole] {
            for direct in [true, false] {
                XCTAssertEqual(try scope(true, owner: window, document: direct, role: role), .field)
                XCTAssertNil(try scope(false, owner: window, document: direct, role: role))
            }
        }
        for document in [false, true] {
            XCTAssertNil(try scope(true, owner: sibling, document: document))
            XCTAssertNil(try scope(true, owner: window, pid: 3101, document: document))
        }
    }

    func testReadableKeyboardEditorDoesNotNeedADocumentSetterToShowTheExactEdit() {
        for kind in ["plain", "secure", "protected", "unknown", "readonly", "marked", "other", "combo", "area", "list"]
        {
            var readValue = false
            let role =
                kind == "area"
                ? kAXTextAreaRole : (["combo", "list"].contains(kind) ? kAXComboBoxRole : kAXTextFieldRole)
            func field(_ key: String) -> AXRead<CFTypeRef> {
                switch key {
                case kAXRoleAttribute: return .value(role as CFString)
                case kAXSubroleAttribute where kind == "secure": return .value(kAXSecureTextFieldSubrole as CFString)
                case "AXProtectedContent" where kind == "protected": return .value(kCFBooleanTrue)
                case "AXProtectedContent" where kind == "unknown": return .unavailable(.cannotComplete)
                case "AXReadOnly" where kind == "readonly": return .value(kCFBooleanTrue)
                case "AXTextInputMarkedRange" where kind == "marked":
                    var marked = CFRange(location: 1, length: 1)
                    return .value(AXValueCreate(.cfRange, &marked)!)
                case kAXNumberOfCharactersAttribute: return .value(NSNumber(value: 3))
                case kAXValueAttribute:
                    readValue = true
                    return .value("abc" as CFString)
                case kAXSelectedTextRangeAttribute:
                    if kind == "list" { return .unsupported }
                    var range = CFRange(location: readValue ? 1 : 0, length: 1)
                    return .value(AXValueCreate(.cfRange, &range)!)
                default: return .unsupported
                }
            }
            let writable: (String) -> AXRead<Bool> = { _ in .value(false) }
            XCTAssertNil(NativeDocumentTextEdit.editableSelection(replace: false, field: field, writable: writable))
            let change = NativeTextPasteObservation.baseline(
                "😀", isEditor: { $0 == role && kind != "other" }, field: field)
            let observable = ["plain", "area", "combo"].contains(kind)
            XCTAssertEqual(readValue, observable, kind)
            XCTAssertEqual(change?.value, observable ? "a😀c" : nil, kind)
            XCTAssertEqual(change?.caret, observable ? 3 : nil, kind)
        }
    }

    func testPasteEvidenceExpiresIfWindowOrCompositionChangesDuringRead() throws {
        let change = try XCTUnwrap(
            NativeTextPasteObservation.Change(
                before: "AB", selection: .init(count: 2, location: 1, length: 0), text: "😀"))
        for state in ["same", "marked", "moved"] {
            var afterValue = false
            let observed = NativeTextPasteObservation.observed(
                change,
                field: { key in
                    switch key {
                    case kAXNumberOfCharactersAttribute: return .value(4 as NSNumber)
                    case kAXValueAttribute:
                        afterValue = true
                        return .value("A😀B" as CFString)
                    case "AXTextInputMarkedRange" where afterValue && state == "marked":
                        var range = CFRange(location: 1, length: 2)
                        return .value(AXValueCreate(.cfRange, &range)!)
                    case kAXSelectedTextRangeAttribute:
                        var range = CFRange(location: 3, length: 0)
                        return .value(AXValueCreate(.cfRange, &range)!)
                    default: return .unsupported
                    }
                }, sameWindow: { !afterValue || state != "moved" }, readRange: { _ in nil })
            XCTAssertEqual(observed, state == "same", state)
        }
    }

    func testExpiredBaselineCannotSpendAnotherObservationBudget() {
        RequestDiagnostics.$observationBudget.withValue(.init(collectionDeadline: 0)) {
            let change = NativeTextPasteObservation.baseline(
                "X",
                isEditor: { _ in
                    XCTFail("no expired scope query")
                    return false
                },
                field: { _ in
                    XCTFail("no expired text read")
                    return .unsupported
                })
            XCTAssertNil(change)
            XCTAssertEqual(RequestDiagnostics.observationBudget?.collectionDeadline, 0)
        }
    }

    func testTemporaryClipboardObservationHonorsProtectedContentEvenWithoutASecureSubrole() {
        for status: AXRead<CFTypeRef> in [.value(kCFBooleanTrue), .unavailable(.cannotComplete)] {
            let change = NativeTextPasteObservation.baseline(
                "Z", isEditor: { _ in true },
                field: { key in
                    switch key {
                    case kAXRoleAttribute: return .value(kAXTextAreaRole as CFString)
                    case "AXProtectedContent": return status
                    case kAXNumberOfCharactersAttribute: return .value(NSNumber(value: 1))
                    case kAXSelectedTextRangeAttribute:
                        var range = CFRange(location: 0, length: 0)
                        return .value(AXValueCreate(.cfRange, &range)!)
                    case kAXValueAttribute: XCTFail("protected value read by optional paste observation")
                    default: break
                    }
                    return .unsupported
                })
            XCTAssertNil(change)
        }
    }

    func testOptionalPasteLiteralRechecksProtectionAfterDispatch() {
        for blocked in [kAXSubroleAttribute, "AXProtectedContent", "none"] {
            let value = NativeTextPasteObservation.literal { key in
                if key == blocked {
                    return .value(key == kAXSubroleAttribute ? kAXSecureTextFieldSubrole as CFTypeRef : kCFBooleanTrue)
                }
                if key == kAXValueAttribute {
                    XCTAssertEqual(blocked, "none")
                    return .value("public" as CFString)
                }
                if key == "AXProtectedContent" { return .value(kCFBooleanFalse) }
                return .unsupported
            }
            XCTAssertEqual(value, blocked == "none" ? "public" : nil)
        }
    }

    func testPasteBaselineDoesNotReadDisabledProtectedMarkedOrOversizeValues() {
        for count in [0, 1, 2, 65537] {
            let change = NativeTextPasteObservation.baseline(
                "Z", isEditor: { _ in true },
                field: { field in
                    switch field {
                    case kAXRoleAttribute: return .value(kAXTextAreaRole as CFString)
                    case kAXEnabledAttribute: return .value(NSNumber(value: count != 0))
                    case kAXSubroleAttribute where count == 1: return .value(kAXSecureTextFieldSubrole as CFString)
                    case kAXNumberOfCharactersAttribute: return .value(NSNumber(value: count))
                    case "AXTextInputMarkedRange" where count == 2:
                        var range = CFRange(location: 0, length: 1)
                        return .value(AXValueCreate(.cfRange, &range)!)
                    case kAXSelectedTextRangeAttribute:
                        var range = CFRange(location: 0, length: 0)
                        return .value(AXValueCreate(.cfRange, &range)!)
                    case kAXValueAttribute: XCTFail("the original value must remain unread")
                    default: break
                    }
                    return .unsupported
                })
            XCTAssertNil(change)
        }
    }

    func testReleasedModifierNeverHoldsPasteContentsForAnUnsentCommand() async throws {
        for replaced in [false, true] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("original", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("temporary")
            if replaced {
                board.clearContents()
                XCTAssertTrue(board.setString("new copy", forType: .string))
            }
            let generation = board.changeCount
            var records = [[String: Any]]()
            let activity = NativeInputActivity(
                operation: "operation", step: 1, command: "clipboard_paste", intent: "paste", target: [:],
                globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] }, emit: { records.append($0) })
            let result = await NativeInputActivity.$current.withValue(activity) {
                await transaction.finish(.modifierOnly) {
                    XCTFail("the target cannot consume a paste without V")
                    return true
                }
            }
            XCTAssertEqual(result, replaced ? .ownershipLost : .restored)
            XCTAssertEqual(board.string(forType: .string), replaced ? "new copy" : "original")
            if replaced { XCTAssertEqual(board.changeCount, generation) }
            let event = try XCTUnwrap(records.first { $0["phase"] as? String == "clipboardHandoff" })
            XCTAssertEqual(event["handoff"] as? String, "modifierOnly")
            XCTAssertEqual(event["consumption"] as? String, "notSent")
            XCTAssertLessThan(try XCTUnwrap(event["handoffIntervalMs"] as? Double), 440)
            XCTAssertFalse(transaction.editObserved)
        }
    }

    func testOnlyACompletedChordCanUseALaterObservedEdit() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("original", forType: .string))
        let early = try PasteboardTransaction(board)
        try early.install("paste")
        var reads = 0
        let clock = ContinuousClock()
        var start = clock.now
        let result = await early.finish(.scopedChordCompleted) {
            XCTAssertEqual(board.string(forType: .string), "paste")
            reads += 1
            return reads == 2
        }
        XCTAssertEqual(result, .restored)
        XCTAssertEqual(reads, 2)
        XCTAssertLessThan(start.duration(to: clock.now), .milliseconds(1200))
        XCTAssertEqual(board.string(forType: .string), "original")

        // V was posted, then release was interrupted. The command can still be consumed.
        let partial = try PasteboardTransaction(board)
        try partial.install("paste")
        start = clock.now
        let fallback = await partial.finish(.chordStarted) {
            XCTFail("after posting V a cancelled chord must retain the ordinary handoff")
            return true
        }
        XCTAssertEqual(fallback, .restored)
        XCTAssertGreaterThanOrEqual(start.duration(to: clock.now), .milliseconds(490))
    }

    func testObservedDelayedEditCanReleaseDuringTheOrdinaryHandoff() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("old", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("paste")
        // The receiver has not edited at release or immediately after key
        // settling. Once it does, waiting half a second would expose the
        // temporary contents to a second foreground paste at 440 ms.
        transaction.finishAtRelease { false }
        let started = ProcessInfo.processInfo.systemUptime
        var reads = 0
        let result = await RequestDiagnostics.$deadline.withValue(started + 0.44) {
            await transaction.finish(.scopedChordCompleted) {
                reads += 1
                return ProcessInfo.processInfo.systemUptime - started >= 0.14
            }
        }
        XCTAssertEqual(result, .restored)
        XCTAssertTrue(transaction.editObserved)
        XCTAssertGreaterThanOrEqual(reads, 2)
        XCTAssertLessThanOrEqual(reads, 5)
        XCTAssertEqual(board.string(forType: .string), "old")
    }

    func testNoReadbackRetainsOrdinaryHandoffEvenIfCancelledOrExpired() async throws {
        for cancelled in [false, true] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("old", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("paste")
            let started = ProcessInfo.processInfo.systemUptime
            let task = Task { @MainActor in
                await RequestDiagnostics.$deadline.withValue(started + 0.24) {
                    await transaction.finish(.scopedChordCompleted) {
                        XCTAssertFalse(Task.isCancelled)
                        return false
                    }
                }
            }
            if cancelled { task.cancel() }
            let result = await task.value
            XCTAssertEqual(result, .restored)
            XCTAssertFalse(transaction.editObserved)
            XCTAssertGreaterThanOrEqual(ProcessInfo.processInfo.systemUptime - started, 0.49)
            XCTAssertEqual(board.string(forType: .string), "old")
        }
    }

    func testClipboardReadbackSharesTheCurrentPollAndRequestDeadline() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("old", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("paste")
        let limit = ProcessInfo.processInfo.systemUptime + 0.08
        RequestDiagnostics.$deadline.withValue(limit) {
            transaction.finishAtRelease {
                let budget = RequestDiagnostics.observationBudget
                XCTAssertEqual(budget?.boundsAXReads, true)
                XCTAssertLessThanOrEqual(budget?.collectionDeadline ?? .infinity, limit)
                return false
            }
        }
        XCTAssertNil(RequestDiagnostics.observationBudget)
        var reads = 0
        let outcome = await transaction.finish(.scopedChordCompleted) {
            reads += 1
            let budget = RequestDiagnostics.observationBudget
            XCTAssertEqual(budget?.boundsAXReads, true)
            let now = ProcessInfo.processInfo.systemUptime
            XCTAssertLessThanOrEqual(budget?.collectionDeadline ?? .infinity, now + 0.1)
            return reads == 2
        }
        XCTAssertEqual(reads, 2)
        XCTAssertNil(RequestDiagnostics.observationBudget)
        XCTAssertEqual(outcome, .restored)
    }

    func testExpiredObservationCannotExtendHandoffOrSkipCleanup() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("old", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("paste")
        let outcome = await RequestDiagnostics.$deadline.withValue(0) {
            transaction.finishAtRelease {
                XCTFail("expired optional read at release")
                return false
            }
            return await transaction.finish(.scopedChordCompleted) {
                XCTFail("expired optional read after settling")
                return false
            }
        }
        XCTAssertEqual(outcome, .restored)
        XCTAssertFalse(transaction.editObserved)
        XCTAssertEqual(board.string(forType: .string), "old")
    }

    func testCompletedEditReturnsTheClipboardBeforeDeliverySettles() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("original", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("paste")
        transaction.finishAtRelease { true }
        // A foreground paste between the final key up and the ordinary
        // delivery-settling timer should already see the original contents.
        XCTAssertEqual(board.string(forType: .string), "original")
        XCTAssertTrue(transaction.editObserved)
        board.clearContents()
        XCTAssertTrue(board.setString("later", forType: .string))
        let generation = board.changeCount
        let outcome = await transaction.finish(.scopedChordCompleted) {
            XCTFail("the settled delivery must not repeat a completed handoff")
            return false
        }
        XCTAssertEqual(outcome, .restored)
        XCTAssertEqual(board.changeCount, generation)
        XCTAssertEqual(board.string(forType: .string), "later")
    }

    func testIncompleteEditStillAllowsTheNormalHandoff() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("original", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("paste")
        transaction.finishAtRelease { false }
        XCTAssertFalse(transaction.editObserved)
        XCTAssertEqual(board.string(forType: .string), "paste")
        let outcome = await transaction.finish(.scopedChordCompleted) { true }
        XCTAssertEqual(outcome, .restored)
        XCTAssertEqual(board.string(forType: .string), "original")
    }

    func testObservedDocumentEditEndsTheHandoffButPreservesALaterOwner() async throws {
        for copied in [false, true] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("original", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("paste")
            let clock = ContinuousClock()
            let start = clock.now
            let result = await transaction.finish(.scopedChordCompleted) {
                if copied {
                    board.clearContents()
                    XCTAssertTrue(board.setString("later", forType: .string))
                }
                return true
            }
            XCTAssertLessThan(start.duration(to: clock.now), .milliseconds(490))
            XCTAssertEqual(result, copied ? .ownershipLost : .restored)
            XCTAssertEqual(board.string(forType: .string), copied ? "later" : "original")
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            receipt.recordAccepted()
            receipt.recordClipboardRestore(result, observed: .wholeValue, mainKeyPosted: true)
            XCTAssertEqual(receipt.confirmation, copied ? "unavailable" : "confirmed")
        }
    }
}
