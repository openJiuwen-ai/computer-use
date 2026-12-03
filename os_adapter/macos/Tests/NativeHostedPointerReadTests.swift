// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeHostedPointerReadTests: XCTestCase {
    @MainActor func testAServiceCellOrCaptionCanIdentifyADifferentRowOfTheSameTable() throws {
        let table = AXUIElementCreateApplication(101), target = AXUIElementCreateApplication(102)
        let other = AXUIElementCreateApplication(103), cell = AXUIElementCreateApplication(104)
        let caption = AXUIElementCreateApplication(105), otherList = AXUIElementCreateApplication(106)
        var row = other, container = table
        var actionOwner: AXUIElement?
        var reads = NativeHostedPointerContent.Reads(deadline: .infinity)
        reads.timeout = { _, _ in .success }
        reads.actions = { node in actionOwner.map { CFEqual(node, $0) } == true ? [kAXPressAction] : [] }
        reads.attribute = { object, key in
            if key == kAXRoleAttribute {
                if CFEqual(object, caption) { return kAXStaticTextRole as CFString }
                if CFEqual(object, cell) { return kAXCellRole as CFString }
                if CFEqual(object, table) || CFEqual(object, otherList) { return kAXOutlineRole as CFString }
                return kAXRowRole as CFString
            }
            guard key == kAXParentAttribute else { return nil }
            if CFEqual(object, caption) { return cell }
            if CFEqual(object, cell) { return row }
            if CFEqual(object, target) { return table }
            if CFEqual(object, other) { return container }
            return nil
        }
        for hit in [cell, caption] {
            row = other
            container = table
            XCTAssertTrue(try NativeHostedPointerContent.hitsOtherControl(hit, target: target, using: reads))
            row = target
            XCTAssertFalse(try NativeHostedPointerContent.hitsOtherControl(hit, target: target, using: reads))
            actionOwner = cell
            XCTAssertTrue(try NativeHostedPointerContent.hitsOtherControl(hit, target: target, using: reads))
            actionOwner = nil
            row = other
            container = otherList
            XCTAssertFalse(try NativeHostedPointerContent.hitsOtherControl(hit, target: target, using: reads))
        }
    }

    @MainActor func testDocumentSheetResolvesTheServiceControlAndOnlyPreparesInputThatNeedsActivity() throws {
        let sheet = AXUIElementCreateApplication(101), field = AXUIElementCreateApplication(202)
        let splitter = AXUIElementCreateApplication(203)
        var childRole: String? = kAXTextFieldRole
        var childSubrole: String? = kAXSearchFieldSubrole
        var buttonActions: [String]? = []
        var fileURL: URL?, selectedFile: Bool?
        let browser = AXUIElementCreateApplication(210), list = AXUIElementCreateApplication(211)
        let item = AXUIElementCreateApplication(212)
        var reads = NativeHostedPointerContent.Reads(deadline: 1, now: { 0 })
        reads.timeout = { _, _ in .success }
        reads.process = { CFEqual($0, sheet) ? 101 : 202 }
        reads.actions = { node in CFEqual(node, field) ? buttonActions : nil }
        reads.attribute = { node, key in
            switch key {
            case kAXRoleAttribute:
                if CFEqual(node, browser) { return kAXBrowserRole as CFString }
                if CFEqual(node, list) { return kAXListRole as CFString }
                if CFEqual(node, item) { return kAXGroupRole as CFString }
                if CFEqual(node, splitter) { return kAXSplitterRole as CFString }
                return (CFEqual(node, sheet) ? kAXSheetRole : childRole) as CFString?
            case kAXSubroleAttribute: return childSubrole as CFString?
            case kAXURLAttribute: return fileURL as CFURL?
            case kAXSelectedAttribute: return selectedFile as CFBoolean?
            case kAXParentAttribute:
                if CFEqual(node, field) { return item }
                if CFEqual(node, item) { return list }
                return nil
            case kAXPositionAttribute:
                var point = CGPoint.zero
                return AXValueCreate(.cgPoint, &point)
            case kAXSizeAttribute:
                var size = CGSize(width: CFEqual(node, splitter) ? 0 : 80, height: 40)
                return AXValueCreate(.cgSize, &size)
            default: return nil
            }
        }
        reads.children = { node, _, _ in CFEqual(node, sheet) ? [splitter, field] : [] }
        let point = CGPoint(x: 20, y: 20)
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 80, height: 40),
                                                title: nil, width: 80, height: 40)
        func clickWindow() throws -> CGWindowID {
            var query = NativePointerRecipient.Queries()
            query.hit = { _, _ in sheet }
            query.actualPID = reads.process
            query.belongs = { node, _, _ in CFEqual(node, sheet) || CFEqual(node, field) }
            query.hostedContent = { root, point, pid, _ in
                try NativeHostedPointerContent.find(root, at: point, presenter: pid, using: reads)
            }
            query.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
            query.webArea = { _, _, _ in nil }
            query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
            query.windowID = { _ in 22 }
            query.mapping = { .init(id: $0, pid: 202, frame: host.frame) }
            query.role = { reads.attribute($0, kAXRoleAttribute) as? String }
            query.serviceReads = { _ in reads }
            let click = try NativePointerRecipient.resolve(host, nativeWindow: sheet, element: nil, at: point,
                                                           using: query, singleLeftClick: true)
            let prepared = try NativePointerRecipient.clickNeedingHostActivity(
                hit: sheet, hitRole: kAXSheetRole, bound: nil, retained: nil, root: sheet, host: host, at: point, using: query)
            if click.isRemote {
                let original = try XCTUnwrap(prepared)
                let source = try XCTUnwrap(original.presentationSource)
                XCTAssertTrue(CFEqual(source.element, field))
                XCTAssertEqual(source.process.pid, 202)
                try original.recheck(click, host: host, at: point, using: query)
                if let first = fileURL, first.isFileURL {
                    func beforeWarmPress(_ sample: NativePointerRecipient.Queries) throws -> NativePointerRecipient {
                        try click.recheckCapturedPosition(
                            host: host, nativeWindow: sheet, point: point, kind: .click,
                            windowHit: { .init(windowServer: .noWindow, accessibility: nil) }, using: sample, singleLeftClick: true)
                    }
                    fileURL = URL(fileURLWithPath: "/fixture/Amber")
                    XCTAssertThrowsError(try original.recheck(click, host: host, at: point, using: query),
                                         "The same AX view can now represent the other file")
                    XCTAssertThrowsError(try beforeWarmPress(query), "A warm click must not follow the reused view to another file") {
                        XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
                    }
                    var precise = query
                    precise.hit = { _, _ in field }
                    XCTAssertThrowsError(try beforeWarmPress(precise), "A direct hit on the same AX object can name a different file")
                    fileURL = first
                    XCTAssertEqual(try beforeWarmPress(query).eventWindow.id, 22)
                    XCTAssertEqual(try beforeWarmPress(precise).eventWindow.id, 22, "The original file may now be directly hit")
                    var absent = query
                    absent.hit = { _, _ in nil }
                    XCTAssertThrowsError(try beforeWarmPress(absent), "The old endpoint cannot establish a file's current point") {
                        XCTAssertEqual(($0 as? DriverError)?.code, .observationIncomplete)
                    }
                    let refreshed = AXUIElementCreateApplication(205)
                    var replaced = query
                    replaced.belongs = { _, _, _ in true }
                    replaced.hostedContent = { _, _, _, _ in [.init(refreshed, sheetControl: .file(first))] }
                    let sameFile = try beforeWarmPress(replaced)
                    replaced.hostedContent = { _, _, _, _ in XCTFail("The same before-down sample is already available"); return [] }
                    try original.recheck(sameFile, host: host, at: point, capturedPointJustResolved: true, using: replaced)
                    var overlapping = query
                    overlapping.hostedContent = { _, _, _, _ in [
                        .init(field, sheetControl: .file(first)), .init(field, sheetControl: .file(URL(fileURLWithPath: "/fixture/Amber")))
                    ] }
                    XCTAssertThrowsError(try beforeWarmPress(overlapping))
                }
                var changed = query
                changed.hostedContent = { _, _, _, _ in [] }
                XCTAssertThrowsError(try original.recheck(click, host: host, at: point, using: changed))
                let neighbor = AXUIElementCreateApplication(204)
                changed.belongs = { node, _, _ in CFEqual(node, sheet) || CFEqual(node, neighbor) }
                changed.hostedContent = { _, _, _, _ in [.init(neighbor)] }
                let replacement = try NativePointerRecipient.resolve(
                    host, nativeWindow: sheet, element: nil, at: point, using: changed, singleLeftClick: true)
                XCTAssertEqual(replacement.eventWindow.id, click.eventWindow.id)
                XCTAssertThrowsError(try original.recheck(replacement, host: host, at: point, using: changed))
                XCTAssertNil(try NativePointerRecipient.clickNeedingHostActivity(
                    hit: sheet, hitRole: kAXSheetRole, bound: splitter, retained: nil, root: sheet,
                    host: host, at: point, using: query))
            } else {
                XCTAssertNil(prepared)
            }
            return click.eventWindow.id
        }
        XCTAssertEqual(try clickWindow(), 22)
        childRole = kAXButtonRole
        XCTAssertThrowsError(try clickWindow())
        childSubrole = nil
        buttonActions = [kAXPressAction]
        XCTAssertEqual(try clickWindow(), 22, "An actionable button published by this sheet has a service endpoint")
        buttonActions = nil
        XCTAssertThrowsError(try clickWindow())
        childSubrole = kAXSearchFieldSubrole
        childRole = nil
        XCTAssertEqual(try clickWindow(), 22, "a search field can still supply its specific subrole")
        childSubrole = nil
        XCTAssertThrowsError(try clickWindow(), "a missing service role cannot turn this click into a host click")
        reads.children = { node, key, _ in
            if CFEqual(node, sheet) { return [browser] }
            if CFEqual(node, browser) { return [list] }
            if CFEqual(node, list) { return key == kAXVisibleChildrenAttribute ? [item] : nil }
            return CFEqual(node, item) ? [field] : []
        }
        childRole = kAXTextFieldRole
        selectedFile = false
        fileURL = URL(fileURLWithPath: "/fixture/Cobalt")
        XCTAssertEqual(try clickWindow(), 22, "The visible selectable file belongs to the original panel service")
        fileURL = URL(string: "https://example.invalid/Cobalt")
        XCTAssertThrowsError(try clickWindow())
        fileURL = URL(fileURLWithPath: "/fixture/Cobalt")
        selectedFile = nil
        XCTAssertThrowsError(try clickWindow(), "A URL by itself does not identify a selectable file")
        reads.process = { _ in 101 }
        XCTAssertEqual(try clickWindow(), host.id)
    }

    @MainActor func testWarmSheetFileChecksTheOriginalURLBeforeTheFirstDown() async throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 80, height: 40),
                                                title: nil, width: 80, height: 40)
        let sheet = AXUIElementCreateApplication(101), field = AXUIElementCreateApplication(202)
        let point = CGPoint(x: 20, y: 20)
        let first = URL(fileURLWithPath: "/fixture/Cobalt"), other = URL(fileURLWithPath: "/fixture/Amber")
        let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: ["x": 20, "y": 20], foreground: false)
        enum Change { case none, afterResolution, afterPointRecheck }
        for move in [false, true] {
            for initial: NativeHostedPointerContent.SheetControl in [.file(first), .search] {
                for change in [Change.none, .afterResolution, .afterPointRecheck] {
                    var liveControl = initial
                    var lastURLReads = 0
                    var query = NativePointerRecipient.Queries()
                    query.hit = { _, _ in sheet }
                    query.hostedContent = { _, _, _, _ in [.init(field, sheetControl: liveControl)] }
                    query.serviceReads = { deadline in
                        var reads = NativeHostedPointerContent.Reads(deadline: deadline)
                        reads.timeout = { _, _ in .success }
                        reads.attribute = { element, attribute in
                            XCTAssertTrue(CFEqual(element, field))
                            XCTAssertEqual(attribute, kAXURLAttribute)
                            lastURLReads += 1
                            return liveControl.fileURL as CFURL?
                        }
                        return reads
                    }
                    query.actualPID = { CFEqual($0, sheet) ? 101 : 202 }
                    query.belongs = { _, _, _ in true }
                    query.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
                    query.webArea = { _, _, _ in nil }
                    query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
                    query.windowID = { _ in 22 }
                    query.mapping = { .init(id: $0, pid: 202, frame: host.frame) }
                    let original = try NativePointerRecipient.resolve(host, nativeWindow: sheet, element: nil, at: point,
                                                                       using: query, singleLeftClick: true)
                    let sequence = try NativePointerEvents(request: intent, from: point, to: nil, viewport: host.frame.size,
                        source: Input.source(), windowID: 22, positionBeforeGesture: move)
                    var posted = [CGEventType]()
                    var lateFile: NativePointerRecipient.FileAtPress?
                    if !move && change == .afterResolution { liveControl = .file(other) }
                    let fileWasReplaced = initial == .file(first) && change != .none
                    do {
                        try await sequence.deliver(check: { _, _ in
                            if let file = lateFile {
                                if change == .afterPointRecheck { liveControl = .file(other) }
                                try file.check(using: query)
                                lateFile = nil
                            }
                        }, post: { event, _ in
                            posted.append(event.type)
                            if event.type == .mouseMoved && change == .afterResolution { liveControl = .file(other) }
                        }, canRelease: { true }, skipped: { XCTFail("unexpected skipped release") }, onDispatch: {}, onPosted: {},
                            beforeFirstInput: { location, _ in
                                XCTAssertEqual(posted.contains(.mouseMoved), move)
                                let next = try original.recheckCapturedPosition(host: host, nativeWindow: sheet, point: location, kind: .click,
                                    windowHit: { .init(windowServer: .noWindow, accessibility: nil) }, using: query, singleLeftClick: true)
                                if original.fileAtPress != nil { lateFile = next.fileAtPress }
                            }, sleep: { _ in })
                        XCTAssertFalse(fileWasReplaced)
                    } catch let error as DriverError {
                        XCTAssertTrue(fileWasReplaced)
                        XCTAssertEqual(error.code, .staleTarget)
                    }
                    XCTAssertEqual(posted.filter { $0 == .mouseMoved }.count, move ? 1 : 0)
                    XCTAssertEqual(posted.filter { $0 == .leftMouseDown || $0 == .leftMouseUp },
                                   fileWasReplaced ? [] : [.leftMouseDown, .leftMouseUp])
                    XCTAssertEqual(lastURLReads, initial == .file(first) && change != .afterResolution ? 1 : 0)
                }
            }
        }
    }

    @MainActor func testOnlyTheBlankInteriorOfAPassiveCellBelongsToItsRetainedRow() throws {
        let row = AXUIElementCreateApplication(101), cell = AXUIElementCreateApplication(102)
        let toggle = AXUIElementCreateApplication(103), otherRow = AXUIElementCreateApplication(104)
        var reads = NativeHostedPointerContent.Reads(deadline: 1, now: { 0 })
        reads.timeout = { _, _ in .success }
        reads.process = { _ in 202 }
        var parent = row, actions: [String]? = [], toggleFrame: CGRect? = CGRect(x: 80, y: 5, width: 18, height: 16)
        reads.actions = { _ in actions }
        reads.children = { node, key, _ in
            XCTAssertTrue(CFEqual(node, cell))
            XCTAssertEqual(key, kAXChildrenAttribute)
            return [toggle]
        }
        reads.attribute = { node, key in
            switch key {
            case kAXRoleAttribute: return (CFEqual(node, cell) ? kAXCellRole : kAXRowRole) as CFString
            case kAXParentAttribute: return parent
            case kAXPositionAttribute:
                guard var point = toggleFrame?.origin else { return nil }
                return AXValueCreate(.cgPoint, &point)
            case kAXSizeAttribute:
                guard var size = toggleFrame?.size else { return nil }
                return AXValueCreate(.cgSize, &size)
            default: return nil
            }
        }
        func passive(at x: CGFloat = 42) throws -> Bool {
            try NativeHostedPointerContent.passiveCell(cell, of: row, at: CGPoint(x: x, y: 12), pid: 202, using: reads)
        }
        XCTAssertTrue(try passive())
        XCTAssertFalse(try passive(at: 88), "A coarse service cell can cover an independently actionable switch")
        parent = otherRow
        XCTAssertFalse(try passive())
        parent = row
        actions = [kAXPressAction]
        XCTAssertFalse(try passive())
        actions = nil
        XCTAssertFalse(try passive())
        actions = []
        toggleFrame = nil
        XCTAssertFalse(try passive(), "The control could cover the point")
    }

    @MainActor func testSlowPositionReadCannotStartAnotherRequestPastTheBudget() throws {
        let root = AXUIElementCreateApplication(101)
        var elapsed = 0.0
        var allowance = Double(AXMessaging.timeoutSeconds)
        var fields = [String](), requestTimeouts = [Double]()
        var reads = NativeHostedPointerContent.Reads(deadline: 0.2)
        reads.now = { elapsed }
        reads.timeout = { proxy, timeout in
            XCTAssertTrue(proxy === root)
            allowance = Double(timeout)
            return .success
        }
        reads.attribute = { _, key in
            fields.append(key)
            requestTimeouts.append(allowance)
            if key == kAXRoleAttribute { elapsed += 0.12; return kAXWindowRole as CFString }
            elapsed += min(allowance, 1.0)
            var point = CGPoint.zero
            return AXValueCreate(.cgPoint, &point)
        }
        let hits = try NativeHostedPointerContent.find(root, at: .zero, presenter: 101, using: reads)
        XCTAssertTrue(hits.isEmpty)
        XCTAssertEqual(fields, [kAXRoleAttribute, kAXPositionAttribute])
        XCTAssertEqual(requestTimeouts.count, 2)
        if let last = requestTimeouts.last { XCTAssertLessThanOrEqual(last, 0.080001) }
        XCTAssertLessThanOrEqual(elapsed, 0.200001)
        XCTAssertEqual(allowance, Double(AXMessaging.timeoutSeconds))
    }

    @MainActor func testSlowRoleOnOrdinaryLocalHitStaysWithinTheOptionalHostingBudget() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 80, height: 40),
                                                title: nil, width: 80, height: 40)
        let window = AXUIElementCreateApplication(101), local = AXUIElementCreateApplication(102)
        var start = 0.0, elapsed = 0.0, allowance = Double(AXMessaging.timeoutSeconds), asks = 0
        var query = NativePointerRecipient.Queries()
        query.hit = { _, _ in local }
        query.actualPID = { _ in host.pid }
        query.serviceReads = { deadline in
            var reads = NativeHostedPointerContent.Reads(deadline: deadline, now: { start + elapsed })
            reads.timeout = { node, seconds in
                XCTAssertTrue(CFEqual(node, local))
                allowance = Double(seconds)
                return .success
            }
            return reads
        }
        query.role = { _ in
            asks += 1
            elapsed += min(1, allowance)
            return kAXButtonRole
        }
        query.belongs = { _, _, _ in XCTFail("A slow optional role does not require another window check"); return false }
        query.hostedContent = { _, _, _, _ in XCTFail("An unconfirmed group does not trigger subtree reads"); return [] }
        start = ProcessInfo.processInfo.systemUptime
        let recipient = try RequestDiagnostics.$deadline.withValue(start + 0.05) {
            try NativePointerRecipient.resolve(host, nativeWindow: window, element: nil, at: CGPoint(x: 10, y: 10),
                                               using: query, singleLeftClick: true)
        }
        XCTAssertEqual(recipient.eventWindow.id, host.id)
        XCTAssertEqual(asks, 1)
        XCTAssertLessThanOrEqual(elapsed, 0.050001)
        XCTAssertEqual(allowance, Double(AXMessaging.timeoutSeconds))
    }

    @MainActor func testLocalHostingGroupChecksItsWindowAndChildrenUnderTheSameDeadline() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 80, height: 40),
                                                title: nil, width: 80, height: 40)
        let window = AXUIElementCreateApplication(101), group = AXUIElementCreateApplication(102)
        var query = NativePointerRecipient.Queries()
        var roleUntil: TimeInterval?, membershipUntil: TimeInterval?, contentUntil: TimeInterval?
        query.hit = { _, _ in group }
        query.actualPID = { _ in host.pid }
        query.role = { _ in kAXGroupRole }
        query.serviceReads = { deadline in
            roleUntil = deadline
            var reads = NativeHostedPointerContent.Reads(deadline: deadline)
            reads.timeout = { _, _ in .success }
            return reads
        }
        query.belongs = { _, _, _ in membershipUntil = RequestDiagnostics.deadline; return true }
        query.hostedContent = { _, _, _, deadline in contentUntil = deadline; return [] }
        let start = ProcessInfo.processInfo.systemUptime
        let recipient = try NativePointerRecipient.resolve(host, nativeWindow: window, element: nil, at: CGPoint(x: 10, y: 10),
                                                           using: query, singleLeftClick: true)
        XCTAssertEqual(recipient.eventWindow.id, host.id)
        let deadline = try XCTUnwrap(roleUntil)
        XCTAssertEqual(membershipUntil, deadline)
        XCTAssertEqual(contentUntil, deadline)
        XCTAssertGreaterThanOrEqual(deadline, start + 0.2)
        XCTAssertLessThanOrEqual(deadline, ProcessInfo.processInfo.systemUptime + 0.2)
        XCTAssertNil(RequestDiagnostics.deadline)
    }

    @MainActor func testUnconfigurableProxyDoesNotStartAnUnboundedRequest() throws {
        let root = AXUIElementCreateApplication(101)
        var reads = NativeHostedPointerContent.Reads(deadline: 1, now: { 0 })
        reads.timeout = { _, _ in .invalidUIElement }
        reads.attribute = { _, _ in XCTFail("unbounded provider read"); return nil }
        let result = try NativeHostedPointerContent.find(root, at: .zero, presenter: 101, using: reads)
        XCTAssertTrue(result.isEmpty)
    }

    @MainActor func testServiceWindowListDiscardsConflictingFramesAndAnIncompleteTimedSample() throws {
        let pid: pid_t = 202
        let root = AXUIElementCreateApplication(pid), a = AXUIElementCreateApplication(21)
        let alias = AXUIElementCreateApplication(22), host = AXUIElementCreateApplication(30)
        var now = 0.0, aliasOffset = 20.0, expire = false
        var reads = NativeHostedPointerContent.Reads(deadline: 1, now: { now })
        reads.timeout = { _, _ in .success }
        reads.process = { CFEqual($0, host) ? 303 : pid }
        reads.children = { element, key, _ in
            XCTAssertTrue(CFEqual(element, root))
            XCTAssertEqual(key, kAXWindowsAttribute)
            return [a, host, alias]
        }
        reads.attribute = { node, key in
            switch key {
            case kAXWindowAttribute: return host
            case kAXRoleAttribute: return kAXWindowRole as CFString
            case kAXPositionAttribute:
                XCTAssertFalse(CFEqual(node, host))
                if CFEqual(node, alias), expire { now = 1 }
                var origin = CGPoint(x: CFEqual(node, alias) ? aliasOffset : 0, y: 0)
                return AXValueCreate(.cgPoint, &origin)
            case kAXSizeAttribute:
                var size = CGSize(width: 100, height: 50)
                return AXValueCreate(.cgSize, &size)
            default: return nil
            }
        }
        func frame() throws -> CGRect? {
            try NativeHostedPointerContent.serviceWindowFrame(of: root, pid: pid, id: 7, using: reads, nativeID: { _ in 7 })
        }
        XCTAssertNil(try frame())
        aliasOffset = 0
        XCTAssertEqual(try frame(), CGRect(x: 0, y: 0, width: 100, height: 50))
        expire = true
        XCTAssertNil(try frame())
    }
}
