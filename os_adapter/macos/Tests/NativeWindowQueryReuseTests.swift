// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWindowQueryReuseTests: XCTestCase {
    @MainActor private final class Catalogue {
        let owner = NSRunningApplication.current
        let app = AXUIElementCreateApplication(1101)
        let field = AXUIElementCreateApplication(1102)
        let sheet = AXUIElementCreateApplication(1103)
        var documents: [AXUIElement]
        var document: AXUIElement { documents[0] }
        var attached = false
        var focused: AXUIElement?
        var roles = [AXUIElement: Int]()
        var unknown = [CFTypeRef?]()
        var ids = [AXUIElement: CGWindowID]()
        var hints = [AXUIElement]()
        var metadata = [String: Int]()

        init(count: Int = 1) {
            documents = (0..<count).map { AXUIElementCreateApplication(pid_t(1200 + $0)) }
        }

        func query() -> NativeWindowQueryAPI {
            var query = NativeWindowQueryAPI(attribute: { [self] node, key in
                switch key {
                case kAXRoleAttribute:
                    roles[node, default: 0] += 1
                    if node == app { return kAXApplicationRole as CFString }
                    if node == field { return kAXTextFieldRole as CFString }
                    if node == document, !unknown.isEmpty { return unknown.removeFirst() }
                    return (node == sheet ? kAXSheetRole : kAXWindowRole) as CFString
                case kAXFocusedWindowAttribute, kAXMainWindowAttribute: return focused ?? document
                case kAXParentAttribute: return node == sheet || node == field ? document : app
                case kAXTitleAttribute, kAXDocumentAttribute, kAXSubroleAttribute:
                    metadata[key, default: 0] += 1
                    if key == kAXTitleAttribute { return "Document" as CFString }
                    if key == kAXDocumentAttribute { return "file:///test" as CFString }
                    return kAXDialogSubrole as CFString
                case kAXModalAttribute: return node == sheet ? kCFBooleanTrue : kCFBooleanFalse
                case "AXSheets": return attached && node == document ? [sheet] as CFArray : nil
                default: return nil
                }
            })
            query.trusted = { true }
            query.application = { [self] _ in app }
            query.read = { [self] node, key in
                node == app && key == kAXWindowsAttribute ? .value(documents as CFArray) : .unsupported
            }
            query.element = { [self] node, key in
                if node == app, key == kAXFocusedUIElementAttribute { return focused ?? field }
                guard key == kAXParentAttribute, node != app else { return nil }
                return node == field || node == sheet ? document : app
            }
            query.pid = { [self] _ in (.success, owner.processIdentifier) }
            query.inputWindow = { [self] _, _, _, _ in focused ?? document }
            query.presentedWindow = { node, _, _, _ in node }
            query.nativeID = { [self] in ids[$0] }
            query.hint = { [self] node, _ in
                hints.append(node)
                return nil
            }
            query.relations.count = { [self] node, _ in (.success, node == document ? (attached ? 2 : 1) : 0) }
            query.relations.range = { [self] _, _, _ in (.success, (attached ? [field, sheet] : [field]) as CFArray) }
            return query
        }
    }

    func testMalformedSheetListCannotCreateModalityOrReparentASibling() throws {
        enum Child: CaseIterable { case field, noRole, unknown, window, sibling, appModal, sheet, modal, malformed }
        enum List: CaseIterable { case direct, fallback, corrected }
        for list in List.allCases {
            for child in Child.allCases {
                let fixture = Catalogue(count: 3)
                let owner = fixture.document, peer = fixture.documents[1], other = fixture.documents[2]
                let candidate = [.sibling, .appModal].contains(child) ? peer : child == .sheet ? fixture.sheet : fixture.field
                let mixed = [candidate, "bad"] as CFArray
                var query = fixture.query()
                let read = query.read, attribute = query.attribute
                query.batch = nil
                query.relations.count = { _, _ in (.success, 0) }
                func modal() -> CFTypeRef? {
                    if child == .modal || child == .appModal { return kCFBooleanTrue }
                    if child == .malformed { return NSNumber(value: 1) }
                    return nil
                }
                query.attribute = { node, key in
                    if node == owner, key == "AXSheets" { return mixed }
                    if node == candidate, key == kAXModalAttribute { return modal() }
                    if node == candidate, key == kAXRoleAttribute {
                        switch child {
                        case .noRole, .modal, .malformed: return nil
                        case .unknown: return kAXUnknownRole as CFString
                        case .window: return kAXWindowRole as CFString
                        default: break
                        }
                    }
                    return attribute(node, key)
                }
                query.read = { node, key in
                    if node == owner, key == "AXSheets" {
                        switch list {
                        case .direct: return .value(mixed)
                        case .fallback: return .unavailable(.cannotComplete)
                        case .corrected: return .value([] as CFArray)
                        }
                    }
                    if node == candidate, key == kAXModalAttribute, let value = modal() { return .value(value) }
                    return read(node, key)
                }
                if list != .direct {
                    query.batch = { node, keys in
                        guard node == owner, keys.first == "AXSheets" else { return (.cannotComplete, nil) }
                        return (.success, [mixed, fixture.app] as CFArray)
                    }
                }
                let access = NativeApplicationAccess(windowQuery: query)
                let boundary = try access.inputBoundary(fixture.owner, nativeWindows: [], contentRoot: owner, required: [owner])
                let issue = list == .direct ? "AXSheets malformed" : list == .fallback ? "AXSheets unavailable" : nil
                XCTAssertEqual(boundary.issue, issue)
                func check(_ rows: [NativeApplicationAccess.Window], _ projection: String) throws {
                    let label = "\(projection) \(list) \(child)"
                    let root = try XCTUnwrap(rows.first { $0.element == owner })
                    let sibling = try XCTUnwrap(rows.first { $0.element == peer })
                    let unrelated = try XCTUnwrap(rows.first { $0.element == other })
                    let graph = NativeWindowBoundary.inputWindows(rows, native: [])
                    let blocked = try NativeWindowBoundary.blocked(root: root.ref, target: root.ref, windows: graph)
                    let elsewhere = try NativeWindowBoundary.blocked(root: unrelated.ref, target: unrelated.ref, windows: graph)
                    let expected = child == .appModal || (list != .corrected && (child == .modal || child == .sheet))
                    XCTAssertEqual(blocked.count, expected ? 1 : 0, label)
                    XCTAssertNil(sibling.parent, label)
                    XCTAssertEqual(elsewhere, child == .appModal ? [sibling.ref] : [], label)
                }
                try check(boundary.windows, "pointer")
                if list == .direct {
                    try check(access.windows(fixture.owner, contentRoot: owner, purpose: .inputValidation), "catalogue")
                }
            }
        }
    }

    func testPartialSheetSlotIsEvidenceOnlyUntilACompleteGetterAndNeverAcrossRows() throws {
        enum Retry: CaseIterable { case unavailable, empty, mixed, wrongSlot, short, transportError }
        enum Query: CaseIterable { case pointer, primary, other, menu }
        for purpose in Query.allCases {
            for retry in Retry.allCases {
                let fixture = Catalogue(count: 2)
                let owner = purpose == .other ? fixture.documents[1] : fixture.document
                let peer = purpose == .other ? fixture.document : fixture.documents[1]
                let initial = fixture.sheet, later = AXUIElementCreateApplication(1104)
                let mixed = [initial, "bad"] as CFArray
                var query = fixture.query(), calls = 0
                let attribute = query.attribute, element = query.element, read = query.read
                func declaration() -> AXRead<CFTypeRef> {
                    calls += 1
                    if retry == .empty { return .value([] as CFArray) }
                    if retry == .mixed { return .value(["bad", later] as CFArray) }
                    return .unavailable(.cannotComplete)
                }
                query.attribute = { node, key in
                    if node == owner, key == "AXSheets" { return declaration().value }
                    if [initial, later].contains(node), key == kAXParentAttribute { return owner }
                    if node == later, key == kAXRoleAttribute { return kAXSheetRole as CFString }
                    if node == later, key == kAXModalAttribute { return kCFBooleanTrue }
                    return attribute(node, key)
                }
                query.read = { node, key in
                    if node == owner, key == "AXSheets" { return declaration() }
                    if key == kAXModalAttribute { return .value([initial, later].contains(node) ? kCFBooleanTrue : kCFBooleanFalse) }
                    return read(node, key)
                }
                query.element = { node, key in
                    if [initial, later].contains(node), key == kAXParentAttribute { return owner }
                    return element(node, key)
                }
                query.relations.count = { _, _ in (.success, 0) }
                query.batch = { node, keys in
                    if node == fixture.app { return (.success, [owner, owner] as CFArray) }
                    let page = node == owner && keys.contains("AXSheets")
                    let sheet = [initial, later].contains(node)
                    var slots: [CFTypeRef] = keys.map { key in
                        if page, retry == .wrongSlot { return key == "AXSheets" ? NSNull() : mixed }
                        switch key {
                        case kAXRoleAttribute: return (sheet ? kAXSheetRole : kAXWindowRole) as CFString
                        case kAXModalAttribute: return sheet ? kCFBooleanTrue : kCFBooleanFalse
                        case kAXParentAttribute: return sheet ? owner : fixture.app
                        case "AXSheets": return page ? mixed : [] as CFArray
                        default: return "Document" as CFString
                        }
                    }
                    if page && retry == .short { slots.removeLast() }
                    return (page && retry == .transportError ? .cannotComplete : .success, slots as CFArray)
                }
                let access = NativeApplicationAccess(windowQuery: query)
                let rows: [NativeApplicationAccess.Window]
                if purpose == .pointer {
                    rows = try access.inputBoundary(fixture.owner, nativeWindows: [], contentRoot: owner,
                                                    required: [owner]).windows
                } else {
                    rows = try access.windows(fixture.owner, contentRoot: fixture.document,
                                              purpose: purpose == .menu ? .menuInputValidation : .inputValidation)
                }
                XCTAssertEqual(calls, 1)
                let root = try XCTUnwrap(rows.first { $0.element == owner })
                let unrelated = try XCTUnwrap(rows.first { $0.element == peer })
                let graph = NativeWindowBoundary.inputWindows(rows, native: [])
                let blocked = try NativeWindowBoundary.blocked(root: root.ref, target: root.ref, windows: graph)
                XCTAssertEqual(try NativeWindowBoundary.blocked(root: unrelated.ref, target: unrelated.ref, windows: graph), [])
                XCTAssertEqual(blocked.count, retry == .mixed ? 2 : retry == .unavailable ? 1 : 0, "\(purpose) \(retry)")
            }
        }
    }

    func testInputKeepsPositiveMembersOfAMalformedSheetReplyWithoutAcceptingForeignRows() throws {
        enum Case: CaseIterable { case prefix, suffix, duplicate, malformed, foreign, dismissed }
        for test in Case.allCases {
            let fixture = Catalogue(count: 2)
            let sheet = fixture.sheet, document = fixture.document
            var query = fixture.query()
            let read = query.read, pid = query.pid
            query.batch = nil
            query.pid = { node in
                if node == sheet, test == .foreign { return (.success, fixture.owner.processIdentifier + 10) }
                return pid(node)
            }
            query.relations.count = { _, _ in (.success, 0) }
            query.read = { node, key in
                if node == document, key == "AXSheets" {
                    switch test {
                    case .prefix: return .value([sheet, "bad"] as CFArray)
                    case .duplicate: return .value([sheet, "bad", sheet] as CFArray)
                    case .malformed: return .value(["bad"] as CFArray)
                    default: return .value(["bad", sheet] as CFArray)
                    }
                }
                if key == kAXModalAttribute {
                    return .value(node == sheet && test != .dismissed ? kCFBooleanTrue : kCFBooleanFalse)
                }
                return read(node, key)
            }
            let boundary = try NativeApplicationAccess(windowQuery: query).inputBoundary(
                fixture.owner, nativeWindows: [], contentRoot: document, required: [document])
            XCTAssertEqual(boundary.issue, "AXSheets malformed")
            let rows = boundary.windows
            let root = try XCTUnwrap(rows.first { $0.element == document })
            let other = try XCTUnwrap(rows.first { $0.element == fixture.documents[1] })
            let present = test != .foreign && test != .malformed
            let sheets = rows.filter { $0.element == sheet }
            XCTAssertEqual(sheets.count, present ? 1 : 0)
            if present { XCTAssertEqual(sheets.first?.parent, root.ref) }
            let graph = NativeWindowBoundary.inputWindows(rows, native: [])
            XCTAssertEqual(try NativeWindowBoundary.blocked(root: other.ref, target: other.ref, windows: graph), [])
            let blocked = try NativeWindowBoundary.blocked(root: root.ref, target: root.ref, windows: graph)
            XCTAssertEqual(blocked.count, present && test != .dismissed ? 1 : 0)
        }
    }

    func testSheetMissingFromOrdinaryChildrenStillNeedsItsOwnFailedDeclaration() throws {
        enum Reply {
            case attached, mixed, empty, unsupported, missing, unavailable, malformed
            func read(_ sheet: AXUIElement) -> AXRead<CFTypeRef> {
                switch self {
                case .attached: return .value([sheet] as CFArray)
                case .mixed: return .value(["bad", sheet] as CFArray)
                case .empty: return .value([] as CFArray)
                case .unsupported: return .unsupported
                case .missing: return .unavailable(.noValue)
                case .unavailable: return .unavailable(.cannotComplete)
                case .malformed: return .value(["bad proxy"] as CFArray)
                }
            }
        }
        enum State { case saved, noHistory, ordinary, closed, invalid, closedOnRetry, reparented, exposedChild, otherWindow }
        enum Expected { case present, absent, unresolved }
        func check(
            _ replies: [Reply], _ expected: Expected, _ state: State = .saved, line: UInt = #line
        ) throws {
            let fixture = Catalogue(count: 2)
            let document = fixture.document, sheet = fixture.sheet, other = fixture.documents[1]
            var query = fixture.query()
            let read = query.read
            let original = NativeApplicationReader.ModalHint(
                identity: .init(window: "observed", element: sheet, native: nil, isSheet: state != .ordinary),
                nativePresence: nil)
            var calls = 0
            query.batch = nil
            // An AXSheet can be declared only by AXSheets. The ordinary
            // children alone cannot then certify that it disappeared.
            query.relations.count = { node, _ in
                (.success, state == .exposedChild && node == document ? 1 : 0)
            }
            query.relations.range = { _, _, _ in (.success, [sheet] as CFArray) }
            query.read = { node, key in
                if node == document, key == "AXSheets" {
                    calls += 1
                    return replies[min(calls - 1, replies.count - 1)].read(sheet)
                }
                if state == .otherWindow, node == other, key == "AXSheets" { return .unavailable(.cannotComplete) }
                if node == sheet {
                    switch key {
                    case kAXModalAttribute:
                        if state == .invalid { return .invalid }
                        return .value(state == .closed ? kCFBooleanFalse : kCFBooleanTrue)
                    case kAXParentAttribute:
                        if state == .closedOnRetry && calls > 1 { return .invalid }
                        return .value(state == .reparented && calls > 1 ? other : document)
                    default: break
                    }
                }
                if key == kAXModalAttribute { return .value(kCFBooleanFalse) }
                return read(node, key)
            }
            let boundary = try NativeApplicationAccess(windowQuery: query).inputBoundary(
                fixture.owner, nativeWindows: [], contentRoot: document, required: [document],
                modalHints: state == .noHistory ? [] : [original])
            XCTAssertEqual(calls, replies.count, line: line)
            XCTAssertEqual(boundary.unresolvedModalHints, expected == .unresolved ? ["observed"] : [], line: line)
            let actual = boundary.windows.first { $0.element == sheet }
            XCTAssertEqual(actual != nil, expected == .present, line: line)
            if expected == .present {
                let parent = try XCTUnwrap(boundary.windows.first { $0.element == document })
                XCTAssertEqual(actual?.parent, parent.ref, line: line)
                XCTAssertEqual(actual?.modal, true, line: line)
            }
        }
        try check([.attached], .present)
        for reply in [Reply.empty, .unsupported, .missing] { try check([reply], .absent) }
        for failure in [Reply.unavailable, .malformed] {
            try check([failure, failure], .unresolved)
            try check([failure, failure], .absent, .closedOnRetry)
            try check([failure, .attached], .present)
            try check([failure, .mixed], .present)
            try check([failure, .empty], .absent)
            try check([failure, .empty], .unresolved, .reparented)
            for state in [State.noHistory, .ordinary, .closed, .invalid] { try check([failure], .absent, state) }
            try check([failure], .present, .exposedChild)
        }
        try check([.empty], .absent, .otherWindow)
    }

    func testOnlyARequiredFreshDeclarationCanShareItsOwnCurrentFocus() throws {
        let fixture = Catalogue()
        // A command-line test process may have no AppKit registration.
        final class Owner: NSRunningApplication, @unchecked Sendable {
            override var processIdentifier: pid_t { getpid() }
        }
        let owner = Owner()
        var query = fixture.query()
        query.pid = { _ in (.success, getpid()) }
        var calls = [String]()
        let hints = [kAXFocusedWindowAttribute, kAXMainWindowAttribute]
        let paired = [kAXWindowsAttribute, kAXFocusedUIElementAttribute]
        var helperHasWindows = false, hintFailed = false
        var packet: CFArray = [fixture.documents, fixture.sheet] as CFArray
        let read = query.read, element = query.element
        query.batch = { node, fields in
            if node != fixture.app { return (.notImplemented, nil) }
            if fields == hints {
                calls.append("hints")
                return hintFailed ? (.cannotComplete, nil) : (.success, [fixture.document, fixture.document] as CFArray)
            }
            XCTAssertEqual(fields, paired)
            calls.append("paired")
            return (.success, packet)
        }
        query.inputWindow = { pid, observed, _, _ in
            calls.append("helper")
            if helperHasWindows { observed?(pid, fixture.app, .value(fixture.documents as CFArray)) }
            return fixture.document
        }
        query.read = { node, key in
            if node == fixture.app, key == kAXWindowsAttribute {
                calls.append("declaration")
                fixture.focused = fixture.sheet
            }
            return read(node, key)
        }
        query.element = { node, key in
            if node == fixture.app, key == kAXFocusedUIElementAttribute { calls.append("focus") }
            return element(node, key)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        func check(_ expected: [String], pointer: Bool = false, purpose: NativeWindowQueryPurpose = .inputValidation,
                   hasSheet: Bool = true, file: StaticString = #filePath, line: UInt = #line) throws {
            calls.removeAll()
            fixture.focused = nil
            let windows = try pointer ? access.inputBoundary(
                owner, nativeWindows: [], contentRoot: fixture.document, required: [fixture.document]).windows :
                access.windows(owner, contentRoot: fixture.document, purpose: purpose)
            XCTAssertEqual(calls, expected, file: file, line: line)
            XCTAssertEqual(windows.contains { $0.element == fixture.sheet }, hasSheet, file: file, line: line)
        }
        try check(["hints", "helper", "paired"])
        try check(["hints", "helper", "paired"], pointer: true)
        helperHasWindows = true
        try check(["hints", "helper", "focus"], hasSheet: false)
        helperHasWindows = false
        try check(["declaration", "hints", "helper", "focus"], purpose: .observation)
        try check(["hints", "helper", "declaration", "focus"], purpose: .menuInputValidation)
        hintFailed = true
        try check(["hints", "helper", "declaration", "focus"])
        hintFailed = false
        // A fallback declaration can change focus. Never use the older, valid
        // focus slot if its companion window array was incomplete or malformed.
        for windows in [["invalid", fixture.document] as CFArray, "malformed" as CFString] as [CFTypeRef] {
            packet = [windows, fixture.field] as CFArray
            try check(["hints", "helper", "paired", "declaration", "focus"])
        }
        packet = [fixture.documents] as CFArray
        try check(["hints", "helper", "paired", "declaration", "focus"])
        packet = [fixture.documents, "invalid"] as CFArray
        try check(["hints", "helper", "paired", "focus"], hasSheet: false)
    }

    func testFirstWindowKeyChecksTheOriginalRootAndAnySheetRevealedByProviderOptIn() throws {
        let fixture = Catalogue(count: 2)
        let owner = fixture.owner
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 0, seconds: 1,
                                            microseconds: 0, executable: "/owned-fixture")
        let mapping = WindowGeometry.WindowMapping(
            id: 710, pid: process.pid, frame: CGRect(x: 20, y: 30, width: 80, height: 90),
            title: "Document", width: 80, height: 90)
        let native = NativeWindows.Window(application: owner, process: process, mapping: mapping, onScreen: true)
        fixture.ids[fixture.document] = mapping.id
        var query = fixture.query()
        let readChildren = query.relations.count
        var enumerations = 0
        query.relations.count = { element, key in
            if CFEqual(element, fixture.document) { enumerations += 1 }
            return readChildren(element, key)
        }
        var declared = true
        let read = query.read
        query.read = { element, key in
            if !declared && key == kAXWindowsAttribute { return .unsupported }
            return read(element, key)
        }
        let objects = NativeApplicationAccess(windowQuery: query)
        let state = NativeDesktopState(applications: objects, appSelections: AppSelections(validateOwner: { _ in }))
        let runtime = NativeExecution(state: state, session: "session", cancelActive: {}, cancelForSharingStop: {})
        runtime.directory = NativeDirectory(state: state, session: "session", windowServices: .init(
            trusted: { true }, activate: { _ in
                fixture.attached = true
                fixture.focused = fixture.sheet
                return .init(kind: .requestReturned, attribute: .manual, writeStatus: .success)
                }, list: { _ in [native] }, owner: { _ in }, process: { _ in process },
                presence: { id in .present([kCGWindowNumber as String: id, kCGWindowOwnerPID as String: process.pid]) })
        )
        let root = try XCTUnwrap(objects.windows(owner, nativeWindows: [native], contentRoot: fixture.document,
                                                 purpose: .inputValidation).first?.ref)
        let entry = state.appSelections.get(owner: owner, root: root)
        runtime.directory.remember(.init(owner: owner, window: root, scope: "surface", parent: nil,
                element: fixture.document, native: native, declaredCaptureWindowID: mapping.id))
        let target = try NativeTarget(["session": "session", "instance": entry.id, "rootWindow": root,
                                       "surface": "surface", "node": NSNull(), "capture": NSNull()]).wire
        let begin = try NativeBeginRequest([
            "mode": "write", "intent": ["kind": "key", "parameters": ["key": "Tab"]], "target": target
        ])
        let access = runtime.resourceAccess
        let retained = try ResolveNativeResourceTargetPass.run(begin, access: access)
        XCTAssertFalse(fixture.attached)
        fixture.focused = fixture.documents[1]
        enumerations = 0
        let binding = try NativeResourceScope.prepareAndCheck(begin, resolved: retained, access: access)
        XCTAssertTrue(NSDictionary(dictionary: binding).isEqual(to: target))
        XCTAssertTrue(fixture.attached)
        XCTAssertEqual(enumerations, 0, "Checking an exact declared root should not fetch the entire content graph")
        XCTAssertFalse(try access.scopes.inputScope(binding).blocked.isEmpty)
        XCTAssertGreaterThan(enumerations, 0, "The input boundary must still look for a newly attached sheet")
        enumerations = 0
        declared = false
        fixture.focused = fixture.document
        _ = try CheckNativeResourceBoundaryPass.run(retained, mode: "write", access: access)
        XCTAssertGreaterThan(enumerations, 0, "Missing declaration needs the full live fallback")
        XCTAssertFalse(state.effectPossible)
    }

    func testFocusWalkEndsAtTheExactApplicationButKeepsARealCycleAndAttachedSheet() throws {
        let fixture = Catalogue(count: 2)
        var query = fixture.query()
        let element = query.element
        var outside = 0, cycle = false
        query.element = { node, key in
            if key == kAXParentAttribute {
                if node == fixture.app {
                    outside += 1
                    return fixture.document
                }
                if cycle && node == fixture.document { return fixture.field }
            }
            return element(node, key)
        }
        let objects = NativeApplicationAccess(windowQuery: query)
        for input in [false, true] {
            for cyclic in [false, true] {
                cycle = cyclic
                fixture.attached = cyclic
                var issues = [String]()
                let windows: [NativeApplicationAccess.Window]
                if input {
                    let live = try objects.inputBoundary(fixture.owner, nativeWindows: [], contentRoot: fixture.document,
                                                         required: [fixture.document], expandMissingRequired: false)
                    if let issue = live.issue { issues.append(issue) }
                    windows = live.windows
                } else {
                    windows = try objects.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation,
                                                  reportIssue: { issues.append($0.detail) })
                }
                XCTAssertEqual(issues.contains("focused surface ancestry incomplete"), cyclic)
                XCTAssertEqual(windows.contains { $0.element == fixture.sheet && $0.modal == true }, cyclic)
            }
        }
        XCTAssertEqual(outside, 0)
        XCTAssertNil(fixture.roles[fixture.app])
    }

    func testReadsOnePositiveRolePerObjectAcrossFocusAndDiscoveryAtEachWindowCount() throws {
        for count in [1, 12, 32] {
            let fixture = Catalogue(count: count)
            let access = NativeApplicationAccess(windowQuery: fixture.query())
            let windows = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
            XCTAssertEqual(windows.map(\.element), fixture.documents)
            // One per window and one for the field. The known AX application
            // is the endpoint of the path, not another possible window.
            XCTAssertEqual(fixture.roles.values.reduce(0, +), count + 1)
            XCTAssertEqual(fixture.roles.count, count + 1)
            XCTAssertNil(fixture.roles[fixture.app])
        }
    }

    func testReadAdmissionDoesNotResolveTheSameWindowTwiceWithoutSuspension() throws {
        let fixture = Catalogue(count: 2)
        let owner = fixture.owner
        var checks = 0
        let state = NativeDesktopState(
            applications: NativeApplicationAccess(windowQuery: fixture.query()),
            appSelections: AppSelections(validateOwner: { _ in }))
        let runtime = NativeExecution(state: state, session: "session", cancelActive: {}, cancelForSharingStop: {})
        runtime.directory = NativeDirectory(state: state, session: "session", windowServices: .init(
            owner: { _ in checks += 1 }, role: { _ in kAXWindowRole }))
        let root = "window"
        let entry = state.appSelections.get(owner: owner, root: root)
        runtime.directory.remember(.init(owner: owner, window: root, scope: "surface", parent: nil,
                element: fixture.document, native: nil, declaredCaptureWindowID: nil))
        let target = try NativeTarget(["session": "session", "instance": entry.id, "rootWindow": root,
                                       "surface": "surface", "node": NSNull(), "capture": NSNull()]).wire
        let begin = try NativeBeginRequest([
            "mode": "read", "intent": ["kind": "read", "parameters": [String: Any]()], "target": target
        ])
        let access = runtime.resourceAccess
        let retained = try ResolveNativeResourceTargetPass.run(begin, access: access)
        XCTAssertGreaterThan(checks, 0)
        let initial = checks
        _ = try NativeResourceScope.prepareAndCheck(begin, resolved: retained, access: access)
        XCTAssertEqual(checks, initial)
        _ = try access.scopes.readScope(target)
        XCTAssertGreaterThan(checks, initial, "A later observation still checks the live owner")
    }

    func testForegroundCatalogueReadsFocusOnlyOnceAndRetainsFocusedSheets() throws {
        let fixture = Catalogue()
        fixture.focused = fixture.sheet
        var query = fixture.query()
        let element = query.element, helper = query.inputWindow
        var reads = 0, malformed = false
        query.batch = { node, keys in
            guard node == fixture.app, keys == [kAXWindowsAttribute, kAXFocusedUIElementAttribute] else {
                return (.notImplemented, nil)
            }
            reads += 1
            return (.success, malformed ? ["bad", fixture.field] as CFArray : [fixture.documents, fixture.sheet] as CFArray)
        }
        query.element = { node, key in
            if key == kAXFocusedUIElementAttribute { reads += 1 }
            return element(node, key)
        }
        query.inputWindow = { pid, observed, timing, roles in
            reads += 1
            return helper(pid, observed, timing, roles)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let windows = try access.windows(fixture.owner, profile: .foreground)
        XCTAssertEqual(Set(windows.map(\.element)), [fixture.document, fixture.sheet])
        XCTAssertEqual(reads, 1)
        malformed = true
        reads = 0
        _ = try access.windows(fixture.owner, profile: .foreground)
        XCTAssertGreaterThan(reads, 1)
    }

    func testForegroundCatalogueKeepsSheetsAndLeavesContentForTheWindowRead() throws {
        let fixture = Catalogue()
        fixture.attached = true
        fixture.focused = fixture.document
        var query = fixture.query()
        let count = query.relations.count
        var contentReads = 0
        query.relations.count = { node, property in
            if node == fixture.field { contentReads += 1 }
            return count(node, property)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let windows = try access.windows(fixture.owner, profile: .foreground)
        XCTAssertEqual(Set(windows.map(\.element)), [fixture.document, fixture.sheet])
        XCTAssertEqual(contentReads, 0)
        _ = try access.windows(fixture.owner)
        XCTAssertGreaterThan(contentReads, 0)
    }

    func testLiveLeafPacketNeverReusesAbsenceOrHidesANewAttachedSurface() throws {
        final class Owner: NSRunningApplication, @unchecked Sendable {
            override var processIdentifier: pid_t { getpid() }
        }
        let owner = Owner()
        for reply in ["newChild", "roleChange", "error", "badSlot", "short", "mixed", "unknownRole"] {
            let fixture = Catalogue()
            fixture.focused = fixture.document
            let leaf = fixture.field, sheet = fixture.sheet
            var query = fixture.query()
            query.pid = { _ in (.success, getpid()) }
            var attached = false
            var probes = 0, counts = 0
            query.relations.count = { node, _ in
                if node == leaf { counts += 1 }
                return (.success, node == fixture.document || node == leaf && attached ? 1 : 0)
            }
            query.relations.range = { node, _, _ in (.success, [node == leaf ? sheet : leaf] as CFArray) }
            query.batch = { element, keys in
                guard element == leaf else { return (.failure, nil) }
                XCTAssertEqual(keys, [kAXRoleAttribute, kAXChildrenAttribute])
                probes += 1
                let role = kAXTextFieldRole as CFString
                guard attached else { return (.success, [role, [] as CFArray] as CFArray) }
                switch reply {
                case "unknownRole": return (.success, [kAXUnknownRole as CFString, [] as CFArray] as CFArray)
                case "roleChange": return (.success, [kAXGroupRole as CFString, [] as CFArray] as CFArray)
                case "error": return (.cannotComplete, nil)
                case "badSlot": return (.success, [role, "invalid" as CFString] as CFArray)
                case "short": return (.success, [role] as CFArray)
                case "mixed": return (.success, [role, [sheet, NSNull()] as CFArray] as CFArray)
                default: return (.success, [role, [sheet] as CFArray] as CFArray)
                }
            }
            let access = NativeApplicationAccess(windowQuery: query)
            func windows() throws -> [AXUIElement] {
                try access.windows(owner, contentRoot: fixture.document, purpose: .inputValidation).map(\.element)
            }
            XCTAssertEqual(try windows(), [fixture.document])
            XCTAssertEqual(counts, 1)
            XCTAssertEqual(try windows(), [fixture.document])
            XCTAssertEqual(probes, 1)
            XCTAssertEqual(counts, 1)
            attached = true
            let roleReads = fixture.roles[leaf, default: 0]
            XCTAssertTrue(try windows().contains(sheet), reply)
            if reply == "unknownRole" { XCTAssertGreaterThan(fixture.roles[leaf, default: 0], roleReads) }
            XCTAssertEqual(probes, 2)
            XCTAssertGreaterThan(counts, 1)
        }
    }

    func testClickResponseQueryNamesTheOnlyWindowWhoseContentCanBeCompared() throws {
        let input = ["kind": "surfaces", "application": "app", "profile": "response"]
        XCTAssertThrowsError(try NativeInspectQuery(input))
        XCTAssertThrowsError(try NativeInspectQuery(input.merging(["rootWindow": "strict"]) { _, new in new }))
        let targeted = input.merging(["responseWindow": "fixed"]) { _, new in new }
        XCTAssertNoThrow(try NativeInspectQuery(targeted))
        XCTAssertThrowsError(try NativeInspectQuery(targeted.merging(["profile": "visual"]) { _, new in new }))
    }

    func testClickResponseProbeDoesNotTouchOtherDocumentsContent() throws {
        final class Owner: NSRunningApplication, @unchecked Sendable {
            override var processIdentifier: pid_t { getpid() }
        }
        let owner = Owner(), fixture = Catalogue(count: 2)
        var query = fixture.query()
        query.pid = { _ in (.success, getpid()) }
        query.configureMessaging = { _, _ in .success }
        var inspected = Set<AXUIElement>()
        query.batch = { node, keys in
            guard keys.contains(kAXValueAttribute) else { return (.failure, nil) }
            inspected.insert(node)
            return (.success, Array(repeating: "value", count: keys.count) as CFArray)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let original = try access.windows(owner)
        XCTAssertTrue(inspected.isEmpty)
        var confirmed = false
        let ref = try XCTUnwrap(original.first(where: { $0.element == fixture.document })?.ref)
        let windows = try access.windows(owner, response: .init(window: ref) { _ in confirmed = true })
        XCTAssertEqual(windows.map(\.ref), original.map(\.ref))
        XCTAssertTrue(confirmed)
        XCTAssertEqual(inspected, [fixture.document, fixture.field])
    }

    func testClickResponseCanCoverAnOrdinaryFormWithoutScanningAnUnboundedList() throws {
        let fixture = Catalogue()
        var query = fixture.query()
        query.configureMessaging = { _, _ in .success }
        query.peerQuery = nil
        var reads = 0
        query.batch = { _, keys in
            reads += 1
            return (.success, Array(repeating: "ok", count: keys.count) as CFArray)
        }
        let items = (0..<480).map { AXUIElementCreateApplication(pid_t(10000 + $0)) }
        func probe(_ count: Int, deadline: TimeInterval = .infinity) throws -> Int? {
            let controls = Array(items.prefix(count))
            var children = Dictionary(uniqueKeysWithValues: controls.map { ($0, [AXUIElement]()) })
            children[fixture.document] = controls
            return try NativeResponseEvidence.display(
                fixture.document, children: children, otherWindows: [], until: deadline, query: query)?.count
        }
        XCTAssertEqual(try probe(160), 161)
        XCTAssertEqual(reads, 161)
        reads = 0
        XCTAssertNil(try probe(480))
        XCTAssertNil(try probe(160, deadline: 0))
        XCTAssertEqual(reads, 0)
    }

    func testResponseCatalogueDistinguishesEmbeddedContentWithoutANewWindow() throws {
        final class Owner: NSRunningApplication, @unchecked Sendable {
            override var processIdentifier: pid_t { getpid() }
        }
        let owner = Owner(), fixture = Catalogue()
        var query = fixture.query()
        query.pid = { _ in (.success, getpid()) }
        query.configureMessaging = { _, _ in .success }
        var name = "Resolve next", x: CGFloat = 30, fieldError = AXError.attributeUnsupported
        query.batch = { node, keys in
            guard keys.contains(kAXValueAttribute), keys.contains(kAXPositionAttribute) else { return (.failure, nil) }
            let values = keys.map { key -> CFTypeRef in
                if key == kAXDescriptionAttribute && node == fixture.field { return name as CFString }
                if key == kAXPositionAttribute {
                    var point = CGPoint(x: x, y: 80)
                    return AXValueCreate(.cgPoint, &point)!
                }
                var error = fieldError
                return AXValueCreate(.axError, &error)!
            }
            return (.success, values as CFArray)
        }
        let embedded = AXUIElementCreateApplication(5600)
        var inserted = false
        let attribute = query.attribute
        query.attribute = { node, key in
            if node == embedded, key == kAXRoleAttribute { return kAXGroupRole as CFString }
            return attribute(node, key)
        }
        query.relations.count = { node, _ in (.success, node == fixture.document ? (inserted ? 2 : 1) : 0) }
        query.relations.range = { _, _, _ in
            (.success, (inserted ? [fixture.field, embedded] : [fixture.field]) as CFArray)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let monitor = NativeResponseEvidence()
        let ref = try XCTUnwrap(access.windows(owner).first?.ref)
        func sample() throws -> String {
            var token: String?
            let windows = try access.windows(owner, response: .init(window: ref) { token = monitor.record($0) })
            XCTAssertEqual(windows.map(\.element), [fixture.document])
            return try XCTUnwrap(token)
        }
        let first = try sample()
        XCTAssertEqual(try sample(), first)
        inserted = true
        let second = try sample()
        XCTAssertNotEqual(first, second)
        XCTAssertEqual(try sample(), second)
        fixture.focused = fixture.document
        let moved = try sample()
        XCTAssertNotEqual(moved, second)
        // Real providers can reuse every single AX object for a late overlay.
        name = "Confirm request"
        let renamed = try sample()
        XCTAssertNotEqual(renamed, moved)
        XCTAssertEqual(try sample(), renamed)
        x += 50
        XCTAssertNotEqual(try sample(), renamed)
        fieldError = .cannotComplete
        var confirmed = false
        let windows = try access.windows(owner, response: .init(window: ref) { _ in confirmed = true })
        XCTAssertEqual(windows.map(\.element), [fixture.document])
        XCTAssertFalse(confirmed)
    }

    func testIncompleteChildrenCannotConfirmAnEarlyClickObservation() throws {
        final class Owner: NSRunningApplication, @unchecked Sendable {
            override var processIdentifier: pid_t { getpid() }
        }
        let owner = Owner(), fixture = Catalogue()
        var query = fixture.query()
        query.pid = { _ in (.success, getpid()) }
        var status = AXError.success
        query.configureMessaging = { _, _ in .success }
        query.batch = { _, keys in
            guard keys.contains(kAXValueAttribute) else { return (.failure, nil) }
            return (.success, Array(repeating: "value", count: keys.count) as CFArray)
        }
        query.relations.count = { node, _ in node == fixture.document ? (.success, 1) : (status, 0) }
        query.relations.single = { _, _ in (status, nil) }
        query.relations.range = { _, _, _ in (.success, [fixture.field] as CFArray) }
        let access = NativeApplicationAccess(windowQuery: query)
        let ref = try XCTUnwrap(access.windows(owner).first?.ref)
        for failure in [AXError.attributeUnsupported, .noValue, .cannotComplete, .success] {
            status = failure
            var confirmed = false
            let windows = try access.windows(owner, response: .init(window: ref) { _ in confirmed = true })
            XCTAssertEqual(windows.map(\.element), [fixture.document])
            XCTAssertEqual(confirmed, failure == .success, "\(failure)")
        }
    }

    func testWindowPeerPacketFallbackFindsNewDeepSheetAndPreservesNativeOrder() throws {
        final class Owner: NSRunningApplication, @unchecked Sendable {
            override var processIdentifier: pid_t { getpid() }
        }
        let owner = Owner(), fixture = Catalogue()
        fixture.focused = fixture.document
        let controls = (2000..<2012).map { AXUIElementCreateApplication(pid_t($0)) }
        var query = fixture.query()
        query.pid = { _ in (.success, getpid()) }
        let attribute = query.attribute
        query.attribute = { node, key in
            if controls.contains(node), key == kAXRoleAttribute { return kAXButtonRole as CFString }
            return attribute(node, key)
        }
        var attached = false
        var independent = [AXUIElement]()
        query.relations.count = { node, _ in
            if node == fixture.document { return (.success, controls.count) }
            if controls.contains(node) { independent.append(node) }
            return (.success, attached && node == controls[3] ? 1 : 0)
        }
        query.relations.range = { node, _, _ in
            (.success, (node == fixture.document ? controls : [fixture.sheet]) as CFArray)
        }
        query.batch = { _, _ in (.failure, nil) }
        query.peerQuery = { element, demand, _ in
            guard case .surface = demand else { return nil }
            var pid: pid_t = 0
            _ = AXUIElementGetPid(element, &pid)
            if pid == 2003 { return nil }
            let raw: CFArray = [kAXButtonRole as CFString, [] as CFArray] as CFArray
            return .init(surface: raw)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        _ = try access.windows(owner, contentRoot: fixture.document, purpose: .inputValidation)
        XCTAssertEqual(independent, controls)
        independent.removeAll()
        // The projected keyboard check also walks the document. A fresh
        // role/children packet can answer a leaf query on that path.
        _ = try access.inputBoundary(
            owner, nativeWindows: [], contentRoot: fixture.document, required: [fixture.document], modalHints: [],
            expandMissingRequired: false)
        XCTAssertEqual(independent, [controls[3]])
        independent.removeAll()
        attached = true
        let keyboard = try access.inputBoundary(
            owner, nativeWindows: [], contentRoot: fixture.document, required: [fixture.document], modalHints: [],
            expandMissingRequired: false)
        XCTAssertTrue(keyboard.windows.contains { $0.element == fixture.sheet && $0.modal == true })
        XCTAssertFalse(independent.isEmpty)
        XCTAssertEqual(Set(independent), [controls[3]])
        independent.removeAll()
        attached = false
        _ = try access.windows(owner, contentRoot: fixture.document, purpose: .inputValidation)
        independent.removeAll()
        attached = true
        let result = try access.windows(owner, contentRoot: fixture.document, purpose: .inputValidation)
        XCTAssertEqual(independent, [controls[3], controls[3]])
        XCTAssertTrue(result.contains { $0.element == fixture.sheet && $0.modal == true })
    }

    func testWheelMembersShareOnlyOneCompleteWindowReadOfTheCurrentCheck() throws {
        let fixture = Catalogue(count: 12)
        let access = NativeApplicationAccess(windowQuery: fixture.query())
        let process = NativeProcessIdentity(pid: fixture.owner.processIdentifier, parent: 1, seconds: 114,
                                            microseconds: 10, executable: "/window-fixture")
        fixture.ids[fixture.document] = 217
        let mapping = WindowGeometry.WindowMapping(
            id: 217, pid: process.pid, frame: CGRect(x: 1, y: 2, width: 600, height: 400),
            title: nil, width: 600, height: 400)
        var native = [NativeWindows.Window(application: fixture.owner, process: process, mapping: mapping, onScreen: true)]
        var reads = 0
        func members(_ phase: NativeWheelWindowRead, _ root: AXUIElement?, complete: Bool = true) throws
            -> [NativeApplicationAccess.Window]
        {
            try phase.read(owner: fixture.owner, root: root, native: native) {
                reads += 1
                return (try access.windows(fixture.owner, nativeWindows: native, contentRoot: root, purpose: .inputValidation),
                        complete)
            }
        }

        let hover = NativeWheelWindowRead()
        for _ in 0..<3 {
            let rows = try members(hover, fixture.document)
            XCTAssertEqual(rows.map(\.element), fixture.documents)
        }
        XCTAssertEqual(reads, 1, "the owner, scroll region and receiver share the current window graph")
        XCTAssertEqual(fixture.roles[fixture.document], 1)
        fixture.attached = true
        let wheel = NativeWheelWindowRead()
        let rows = try members(wheel, fixture.document)
        XCTAssertEqual(reads, 2)
        let sheet = try XCTUnwrap(rows.first { $0.element == fixture.sheet })
        XCTAssertEqual(sheet.parent, rows[0].ref)
        XCTAssertEqual(sheet.modal, true)

        native[0].parentID = 822
        _ = try members(wheel, fixture.document)
        _ = try members(wheel, fixture.documents[1])
        XCTAssertEqual(reads, 4, "a changed native edge or interaction root must be re-read")
        _ = try members(wheel, fixture.document, complete: false)
        _ = try members(wheel, fixture.document)
        XCTAssertEqual(reads, 6, "a partial AX graph cannot settle another member's query")
        native = []
        _ = try members(wheel, fixture.document)
        _ = try members(wheel, fixture.document)
        XCTAssertEqual(reads, 8, "absent native coverage cannot prove an unchanged window graph")
    }

    func testNextCollectionUsesLiveChildrenAndModalOwnership() throws {
        let fixture = Catalogue()
        let access = NativeApplicationAccess(windowQuery: fixture.query())
        XCTAssertEqual(try access.windows(fixture.owner).count, 1)
        fixture.attached = true
        let windows = try access.windows(fixture.owner)
        XCTAssertEqual(windows.count, 2)
        let sheet = try XCTUnwrap(windows.first { $0.element == fixture.sheet })
        XCTAssertEqual(sheet.parent, windows[0].ref)
        XCTAssertEqual(sheet.modal, true)
        XCTAssertEqual(fixture.roles[fixture.document], 2)
        XCTAssertEqual(fixture.roles[fixture.sheet], 1)
    }

    func testFailedEmptyAndMalformedRolesDoNotSuppressLaterEvidence() throws {
        let fixture = Catalogue()
        fixture.unknown = [nil, "" as CFString, kCFBooleanTrue, kAXUnknownRole as CFString]
        let access = NativeApplicationAccess(windowQuery: fixture.query())
        let windows = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
        XCTAssertEqual(windows.first?.element, fixture.document)
        XCTAssertEqual(fixture.roles[fixture.document], 5)
        XCTAssertTrue(fixture.unknown.isEmpty)
    }

    func testSelectedMembershipOnlyReusesAPositiveRoleForThisObjectAndThisWalk() {
        let root = AXUIElementCreateApplication(getpid())
        let peer = AXUIElementCreateApplication(1910)
        let samples = NativeWindowRoleSamples()
        XCTAssertNil(samples.read(root) { nil })
        XCTAssertEqual(samples.read(root) { "" }, "")
        XCTAssertEqual(samples.read(root) { kAXUnknownRole }, kAXUnknownRole)
        XCTAssertEqual(samples.read(peer) { kAXButtonRole }, kAXButtonRole)
        XCTAssertEqual(samples.read(root) { kAXWindowRole }, kAXWindowRole)
        // Trap an unnecessary selected-window getter before any AX call.
        // The receiver is this test process. No real desktop is required.
        let expired = ObservationBudget(deadline: 0, startedAt: 0, clock: {
            XCTFail("membership queried a role already supplied in this walk")
            return 1
        }, boundsAXReads: true)
        let owner = RequestDiagnostics.$observationBudget.withValue(expired) {
            WindowGeometry.owningWindow(root, pid: getpid(), in: root, roles: samples)
        }
        XCTAssertEqual(owner, root)
        let next = NativeWindowRoleSamples()
        XCTAssertEqual(next.read(root) { kAXSheetRole }, kAXSheetRole)
        XCTAssertEqual(samples.read(root) { nil }, kAXWindowRole)
    }

    func testHelperRolesReachTheCollectorButDoNotSurviveAKeyWindowSwitchOrRecreation() throws {
        let fixture = Catalogue(count: 2)
        var query = fixture.query()
        let getter = query.attribute
        query.inputWindow = { _, _, _, roles in
            let window = fixture.focused ?? fixture.document
            _ = roles.read(window) { getter(window, kAXRoleAttribute) as? String }
            return window
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let first = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
        XCTAssertEqual(fixture.roles[fixture.document], 1)
        let original = fixture.document
        fixture.focused = fixture.documents[1]
        fixture.documents[0] = AXUIElementCreateApplication(1500)
        let next = try access.windows(fixture.owner, contentRoot: original, purpose: .inputValidation)
        XCTAssertEqual(next.map(\.element), fixture.documents)
        XCTAssertFalse(next.contains { $0.ref == first[0].ref })
        XCTAssertEqual(next[1].ref, first[1].ref)
        XCTAssertGreaterThan(fixture.roles[fixture.documents[1]] ?? 0, 1)
        XCTAssertEqual(fixture.roles[original], 1)
    }

    func testBoundInputSkipsDisplayMetadataWithoutLosingTheGraph() throws {
        let fixture = Catalogue(count: 32)
        fixture.attached = true
        let access = NativeApplicationAccess(windowQuery: fixture.query())
        let displayed = try access.windows(fixture.owner)
        XCTAssertEqual(displayed.first?.kind, "dialog")
        XCTAssertEqual(displayed.first?.document, "file:///test")
        XCTAssertEqual(fixture.metadata[kAXTitleAttribute], 33)
        fixture.metadata.removeAll()
        let checked = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
        XCTAssertEqual(checked.map(\.ref), displayed.map(\.ref))
        XCTAssertEqual(checked.map(\.parent), displayed.map(\.parent))
        XCTAssertEqual(checked.map(\.modal), displayed.map(\.modal))
        XCTAssertEqual(checked.last?.kind, "sheet")
        XCTAssertTrue(fixture.metadata.isEmpty, "\(fixture.metadata)")
        let menu = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .menuInputValidation)
        XCTAssertEqual(menu.map(\.kind), displayed.map(\.kind))
        XCTAssertEqual(menu.map(\.document), displayed.map(\.document))
    }

    func testWideBoundGraphPreservesASharedListAndAnUndeclaredSheetOnAnotherDocument() throws {
        let fixture = Catalogue(count: 32)
        let opener = AXUIElementCreateApplication(1600), list = AXUIElementCreateApplication(1601)
        var children = [AXUIElement: [AXUIElement]]()
        var roles = [opener: kAXComboBoxRole, list: kAXListRole]
        for (index, window) in fixture.documents.enumerated() {
            let buttons = (0..<10).map { AXUIElementCreateApplication(pid_t(2000 + index * 10 + $0)) }
            for button in buttons { roles[button] = kAXButtonRole }
            children[window] = buttons
        }
        children[fixture.document]?.append(opener)
        children[opener] = [list]
        children[fixture.documents[1]]?.append(list)
        children[fixture.documents[31]]?.append(fixture.sheet)
        var query = fixture.query()
        let getter = query.attribute
        query.attribute = { node, key in
            if key == kAXRoleAttribute, let role = roles[node] { return role as CFString }
            return getter(node, key)
        }
        query.relations.count = { node, _ in (.success, children[node]?.count ?? 0) }
        query.relations.range = { node, _, _ in (.success, children[node] as CFArray?) }
        let access = NativeApplicationAccess(windowQuery: query)
        let windows = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
        XCTAssertEqual(windows.count, 33)
        XCTAssertEqual(windows[1].contentHost, windows[0].ref)
        XCTAssertEqual(windows[1].contentElement, list)
        XCTAssertEqual(windows.last?.element, fixture.sheet)
        XCTAssertEqual(windows.last?.parent, windows[31].ref)
        XCTAssertEqual(windows.last?.modal, true)
    }

    func testCancelledCollectorDropsSamplesBeforeAnotherRequest() async throws {
        let fixture = Catalogue()
        var query = fixture.query()
        let getter = query.attribute
        query.inputWindow = { _, _, _, roles in
            let first = fixture.roles[fixture.document] == nil
            _ = roles.read(fixture.document) { getter(fixture.document, kAXRoleAttribute) as? String }
            if first { withUnsafeCurrentTask { $0?.cancel() } }
            return fixture.document
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let cancelled = Task { @MainActor in
            do {
                _ = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
                XCTFail("A cancelled input check must not publish its graph")
            } catch is CancellationError { }
        }
        try await cancelled.value
        XCTAssertEqual(fixture.roles[fixture.document], 1)
        let next = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
        XCTAssertEqual(next.map(\.element), fixture.documents)
        XCTAssertEqual(fixture.roles[fixture.document], 2)
    }

    func testWindowLinksSkipInvalidValuesWithoutExtendingTheRequestedRange() {
        let first = AXUIElementCreateApplication(1200)
        let other = AXUIElementCreateApplication(1201)
        for invalid in [NSNull(), NSNumber(value: 7), "bad" as NSString] as [AnyObject] {
            let raw = [invalid, first, other] as CFArray
            let prefix = WindowGeometry.relatedElements(raw, limit: 2)
            XCTAssertEqual(prefix.count, 1)
            XCTAssertTrue(prefix.first.map { CFEqual($0, first) } == true)
            XCTAssertTrue(prefix.allSatisfy { CFGetTypeID($0) == AXUIElementGetTypeID() })
            XCTAssertEqual(WindowGeometry.relatedElements(raw).count, 2)
            XCTAssertNil(AXAccess.completeElements(raw))
        }
    }

    func testMalformedCatalogueEntriesNeverBecomeWindowProxiesOrHideValidPeers() throws {
        for property in [kAXWindowsAttribute, "AXSheets"] {
            let fixture = Catalogue(count: 2)
            var query = fixture.query()
            let read = query.read
            query.read = { node, key in
                if key == kAXWindowsAttribute, property == key {
                    let windows: [AnyObject] = [fixture.document, NSNull(), fixture.documents[1]]
                    return .value(windows as CFArray)
                }
                return read(node, key)
            }
            let attribute = query.attribute
            query.attribute = { node, key in
                if key == "AXSheets", property == key, node == fixture.document {
                    let sheets: [AnyObject] = [NSNumber(value: 4), fixture.sheet]
                    return sheets as CFArray
                }
                return attribute(node, key)
            }
            var invalid = 0
            query.presentedWindow = { node, _, _, _ in
                guard CFGetTypeID(node) == AXUIElementGetTypeID() else {
                    invalid += 1
                    return fixture.document
                }
                return node
            }
            var issues: [String] = []
            let windows = try NativeApplicationAccess(windowQuery: query).windows(
                fixture.owner, contentRoot: fixture.document, purpose: .inputValidation,
                reportIssue: { issues.append($0.detail) })
            XCTAssertEqual(invalid, 0, property)
            XCTAssertTrue(issues.contains { $0.contains(property) }, property)
            XCTAssertTrue(windows.contains { CFEqual($0.element, fixture.documents[1]) }, property)
            if property == "AXSheets" {
                XCTAssertTrue(windows.contains { CFEqual($0.element, fixture.sheet) && $0.modal == true })
            }
        }
    }

    func testInputChildWithUnavailableRoleNeedsItsExactSheetEdgeAndLiveModalValue() throws {
        enum Reply: CaseIterable { case missing, empty, unknown, disabled, unavailable, malformed, foreign, replaced, control }
        for purpose in [NativeWindowQueryPurpose.inputValidation, .menuInputValidation, .observation] {
            for reply in Reply.allCases {
                let fixture = Catalogue(count: 2)
                let owner = fixture.document, sheet = fixture.sheet
                let replacement = AXUIElementCreateApplication(1371)
                var attached = true
                var query = fixture.query()
                let attribute = query.attribute, pid = query.pid
                query.batch = nil
                query.pid = { node in
                    if node == sheet, reply == .foreign { return (.success, fixture.owner.processIdentifier + 1) }
                    return pid(node)
                }
                query.presentedWindow = { node, _, _, _ in node == sheet && reply == .replaced ? replacement : node }
                // Only the direct sheet edge can identify a surface or name its owner.
                query.relations.count = { _, _ in (.success, 0) }
                query.attribute = { node, key in
                    if node == owner, key == "AXSheets" { return (attached ? [sheet] : []) as CFArray }
                    guard node == sheet || node == replacement else { return attribute(node, key) }
                    switch key {
                    case kAXRoleAttribute:
                        if reply == .control { return kAXTextFieldRole as CFString }
                        if reply == .empty { return "" as CFString }
                        if reply == .unknown { return kAXUnknownRole as CFString }
                        return nil
                    case kAXModalAttribute:
                        if reply == .unavailable { return nil }
                        if reply == .malformed { return NSNumber(value: 1) }
                        return reply == .disabled ? kCFBooleanFalse : kCFBooleanTrue
                    default: return nil
                    }
                }
                let access = NativeApplicationAccess(windowQuery: query)
                func check() throws {
                    let rows = try access.windows(fixture.owner, contentRoot: owner, purpose: purpose)
                    let root = try XCTUnwrap(rows.first { $0.element == owner })
                    let peer = try XCTUnwrap(rows.first { $0.element == fixture.documents[1] })
                    let graph = NativeWindowBoundary.inputWindows(rows, native: [])
                    XCTAssertEqual(try NativeWindowBoundary.blocked(root: peer.ref, target: peer.ref, windows: graph), [])
                    let blocked = try NativeWindowBoundary.blocked(root: root.ref, target: root.ref, windows: graph)
                    let eligible = attached && purpose != .observation && [.missing, .empty, .unknown, .disabled].contains(reply)
                    if eligible, let child = rows.first(where: { $0.element == sheet }) {
                        XCTAssertEqual(child.parent, root.ref)
                        XCTAssertEqual(child.modal, reply != .disabled)
                        XCTAssertEqual(child.kind, "sheet")
                        XCTAssertEqual(blocked, reply == .disabled ? [] : [child.ref])
                    } else {
                        XCTAssertFalse(eligible, "lost a declared sheet in \(purpose) after \(reply)")
                        XCTAssertEqual(rows.map(\.element), fixture.documents)
                        XCTAssertEqual(blocked, [])
                    }
                }
                try check()
                attached = false
                try check()
            }
        }
    }

    func testKnownSheetModalSurvivesFailedRoleAndScalarRetryOnTheSameDeclaredRoot() throws {
        for earlier in [true, false] {
            for disabled in [true, false] {
                let fixture = Catalogue(count: 2)
                let sheet = fixture.sheet, owner = fixture.document
                fixture.documents.append(sheet)
                var query = fixture.query()
                let attribute = query.attribute
                var reported = false
                query.attribute = { node, key in
                    if node == sheet {
                        if key == kAXRoleAttribute { return nil }
                        if key == kAXModalAttribute { return disabled ? kCFBooleanFalse : nil }
                    }
                    return attribute(node, key)
                }
                query.relations.count = { _, _ in (.success, 0) }
                query.batch = { node, fields in
                    if node == fixture.app { return (.success, [owner, owner] as CFArray) }
                    if node == sheet {
                        guard fields.first == kAXRoleAttribute else { return (.cannotComplete, nil) }
                        reported = true
                        return (.success, [kAXUnknownRole, earlier, [], owner] as CFArray)
                    }
                    if node == owner { return (.success, [false, [sheet]] as CFArray) }
                    return (.success, [kAXWindowRole, false, [], fixture.app] as CFArray)
                }
                let rows = try NativeApplicationAccess(windowQuery: query).windows(
                    fixture.owner, contentRoot: owner, purpose: .inputValidation)
                XCTAssertTrue(reported)
                let root = try XCTUnwrap(rows.first { $0.element == owner })
                let peer = try XCTUnwrap(rows.first { $0.element == fixture.documents[1] })
                let graph = NativeWindowBoundary.inputWindows(rows, native: [])
                XCTAssertEqual(try NativeWindowBoundary.blocked(root: peer.ref, target: peer.ref, windows: graph), [])
                let blocked = try NativeWindowBoundary.blocked(root: root.ref, target: root.ref, windows: graph)
                XCTAssertEqual(blocked.count, earlier && !disabled ? 1 : 0)
            }
        }
    }

    func testInputPartialSheetParentCannotTurnRoleRecoveryIntoAnApplicationModal() throws {
        enum Reverse: CaseIterable { case unavailable, bound, sibling, application }
        func run(_ reverse: Reverse, role: String?) throws {
            let fixture = Catalogue(count: 3)
            let owner = fixture.document, peer = fixture.documents[1], other = fixture.documents[2], sheet = fixture.sheet
            fixture.documents.append(sheet)
            var query = fixture.query()
            let attribute = query.attribute, element = query.element, read = query.read
            query.batch = nil
            query.relations.count = { _, _ in (.success, 0) }
            query.attribute = { node, key in
                if node == owner && key == "AXSheets" { return [sheet, NSNull()] as CFArray }
                if node == sheet {
                    if key == kAXRoleAttribute { return role as CFString? }
                    if key == kAXModalAttribute { return kCFBooleanTrue }
                    if key == kAXParentAttribute {
                        switch reverse {
                        case .unavailable: return nil
                        case .bound: return owner
                        case .sibling: return peer
                        case .application: return fixture.app
                        }
                    }
                }
                return attribute(node, key)
            }
            let sample = query.attribute
            query.element = { node, key in
                guard node == sheet, key == kAXParentAttribute else { return element(node, key) }
                return sample(node, key).map { unsafeDowncast($0, to: AXUIElement.self) }
            }
            query.read = { node, key in
                if (node == owner && key == "AXSheets") || (node == sheet && key == kAXModalAttribute),
                    let value = sample(node, key) { return .value(value) }
                return read(node, key)
            }
            let access = NativeApplicationAccess(windowQuery: query)
            func check(_ rows: [NativeApplicationAccess.Window], projection: String) throws {
                let child = try XCTUnwrap(rows.first { $0.element == sheet })
                let graph = NativeWindowBoundary.inputWindows(rows, native: [])
                for document in [owner, peer, other] {
                    let root = try XCTUnwrap(rows.first { $0.element == document })
                    let blocked = try NativeWindowBoundary.blocked(root: root.ref, target: root.ref, windows: graph)
                    let affected = reverse == .application || document == (reverse == .sibling ? peer : owner)
                    XCTAssertEqual(blocked, affected ? [child.ref] : [], "\(projection) \(reverse) \(role ?? "nil")")
                    if affected && reverse != .application { XCTAssertEqual(child.parent, root.ref) }
                }
            }
            try check(access.windows(fixture.owner, contentRoot: peer, purpose: .inputValidation), projection: "catalogue")
            try check(access.inputBoundary(
                fixture.owner, nativeWindows: [], contentRoot: peer, required: [peer]).windows, projection: "pointer")
        }
        for reverse in Reverse.allCases {
            try run(reverse, role: nil)
            try run(reverse, role: kAXUnknownRole)
            try run(reverse, role: kAXSheetRole)
        }
    }

    func testExactIDDoesNotReadGeometryAndMissingIDStillUsesHint() throws {
        let fixture = Catalogue(count: 2)
        fixture.ids[fixture.document] = 710
        let process = NativeProcessIdentity(pid: fixture.owner.processIdentifier, parent: 0, seconds: 1,
                                            microseconds: 0, executable: "/owned-fixture")
        let frame = CGRect(x: 20, y: 30, width: 80, height: 90)
        let native = [CGWindowID(710), 711].map { id in
            let mapping = WindowGeometry.WindowMapping(
                id: id, pid: process.pid, frame: frame, title: id == 710 ? "Other" : "Document", width: 80, height: 90)
            return NativeWindows.Window(application: fixture.owner, process: process, mapping: mapping, onScreen: true)
        }
        var query = fixture.query()
        query.hint = { node, _ in
            fixture.hints.append(node)
            return .init(frame: frame, title: "Document", id: nil)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        func resolve() throws -> [NativeApplicationReader.Window] {
            try access.windows(fixture.owner, nativeWindows: native, contentRoot: fixture.document,
                               purpose: .inputValidation)
        }
        let windows = try resolve()
        XCTAssertEqual(windows.map(\.element), fixture.documents)
        XCTAssertEqual(windows.map(\.nativeID), [710, nil])
        XCTAssertEqual(fixture.hints, [fixture.documents[1]])
        fixture.ids[fixture.documents[1]] = 711
        let exact = try resolve()
        XCTAssertEqual(exact.map(\.nativeID), [710, 711])
        XCTAssertEqual(exact.map(\.ref), windows.map(\.ref))
        XCTAssertEqual(fixture.hints, [fixture.documents[1]])
    }

    func testOnlyTheResolvedWindowSuppliesTheCurrentUnit() throws {
        let window = AXUIElementCreateApplication(1102)
        let later = AXUIElementCreateApplication(1103)
        let wire: [String: Any] = ["node": "editor", "surface": "a"]
        func scope(_ window: AXUIElement, menu: AXUIElement? = nil) -> NativeInputScope {
            .init(wire: wire, application: .current, window: window, menuRoot: menu, blocked: [])
        }
        var reads = 0
        func sample(_ raw: [String: Any]) -> NativeInputScope {
            reads += 1
            XCTAssertEqual(raw["node"] as? String, "editor")
            return scope(later)
        }
        let current = NativeInputBinding(scope(window))
        XCTAssertEqual(current.node, "editor")
        XCTAssertEqual(try current.unit.resolve(sample).requireWindow(), window)
        XCTAssertEqual(reads, 0)
        let popup = NativeInputBinding(wire: wire, blocked: [], node: "editor")
        let menu = NativeInputBinding(scope(window, menu: later))
        for target in [NativeUnitTarget.live(wire), popup.unit, menu.unit] {
            XCTAssertEqual(try target.resolve(sample).requireWindow(), later)
        }
        XCTAssertEqual(reads, 3)
    }

    func testOtherDeclaredRootSharesRoleAndFirstParentWithoutDroppingDeepSheetOrLastParentCheck() throws {
        let fixture = Catalogue(count: 2)
        let other = fixture.documents[1]
        var query = fixture.query()
        let attr = query.attribute, element = query.element
        var linked = 0, final = 0, malformed = false, nested = true
        query.attribute = { node, key in
            if node == other, key == kAXParentAttribute {
                final += 1
                return fixture.document // The owner changed since the row was read.
            }
            return attr(node, key)
        }
        query.element = { node, key in
            if node == other, key == kAXParentAttribute { linked += 1 }
            return element(node, key)
        }
        query.batch = { node, fields in
            if node == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
            if fields.count == 2 { return (.success, [node == fixture.sheet, []] as CFArray) }
            XCTAssertEqual(node, other)
            XCTAssertEqual(fields, [kAXRoleAttribute, kAXModalAttribute, "AXSheets", kAXParentAttribute])
            if malformed { return (.success, [kAXUnknownRole, false, [], "not an AX object"] as CFArray) }
            return (.success, [kAXWindowRole, false, [], fixture.app] as CFArray)
        }
        let count = query.relations.count, range = query.relations.range
        query.relations.count = { node, key in
            if nested && node == fixture.field { return (.success, 1) }
            return count(node, key)
        }
        query.relations.range = { node, key, length in
            if nested && node == fixture.field { return (.success, [fixture.sheet] as CFArray) }
            return range(node, key, length)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        func check() throws -> [NativeApplicationAccess.Window] {
            try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
        }
        let windows = try check()
        XCTAssertEqual(fixture.roles[other, default: 0], 0)
        XCTAssertEqual(linked, 0)
        XCTAssertEqual(final, 1)
        XCTAssertEqual(windows.first { $0.element == other }?.parent, windows.first?.ref)
        let sheet = try XCTUnwrap(windows.first { $0.element == fixture.sheet })
        XCTAssertEqual(sheet.parent, windows.first?.ref)
        XCTAssertEqual(sheet.modal, true)
        malformed = true
        nested = false
        let next = try check()
        XCTAssertEqual(next.map(\.element), fixture.documents)
        XCTAssertEqual(fixture.roles[other], 1)
        XCTAssertEqual(linked, 1)
        XCTAssertEqual(final, 2)
    }

    func testRoleRetryKeepsOnlyPositiveBoundaryEvidenceUntilACompleteNewRead() throws {
        enum Initial: CaseIterable { case modal, sheet, neither }
        enum Retry: CaseIterable { case unavailable, numericZero, numericOne, cleared }
        for captured in [false, true] {
            for original in Initial.allCases {
                for reply in Retry.allCases {
                    let fresh = reply == .cleared
                    let number: NSNumber? = reply == .numericZero ? 0 : reply == .numericOne ? 1 : nil
                    let fixture = Catalogue(count: 2)
                    let other = fixture.documents[1]
                    var query = fixture.query()
                    var roleFailed = false, refreshed = false
                    let attribute = query.attribute, element = query.element, read = query.read
                    query.attribute = { node, key in
                        if node == other {
                            if key == kAXRoleAttribute { refreshed = true }
                            if key == kAXModalAttribute { return number }
                            if key == "AXSheets" { return nil }
                        }
                        if node == fixture.sheet, key == kAXParentAttribute { return other }
                        return attribute(node, key)
                    }
                    query.element = { node, key in
                        if node == fixture.sheet, key == kAXParentAttribute { return other }
                        return element(node, key)
                    }
                    query.read = { node, key in
                        if node == other, captured {
                            if key == kAXModalAttribute {
                                if let number { return .value(number) }
                                return fresh ? .value(kCFBooleanFalse) : .unavailable(.cannotComplete)
                            }
                            // This is the first sheet declaration, after the role retry.
                            if key == "AXSheets" {
                                return .value((!fresh && original == .sheet ? [fixture.sheet] : []) as CFArray)
                            }
                        }
                        if node == other, [kAXModalAttribute, "AXSheets"].contains(key) { return .unavailable(.cannotComplete) }
                        return read(node, key)
                    }
                    query.relations.count = { _, _ in (.success, 0) }
                    query.batch = { node, fields in
                        if node == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
                        if captured, fields.first == "AXSheets" {
                            return (.success, [[] as CFArray, fixture.app] as CFArray)
                        }
                        if node == other, fields.first == kAXRoleAttribute {
                            roleFailed = true
                            if captured { return (.success, [kAXUnknownRole, original == .modal] as CFArray) }
                            let sheets = original == .sheet ? [fixture.sheet] : []
                            return (.success, [kAXUnknownRole, original == .modal, sheets, fixture.app] as CFArray)
                        }
                        if node == other, !fresh { return (.cannotComplete, nil) }
                        var values: [CFTypeRef] = [node == fixture.sheet ? kCFBooleanTrue : kCFBooleanFalse, [] as CFArray]
                        if fields.contains(kAXParentAttribute) { values.append(node == fixture.sheet ? other : fixture.app) }
                        return (.success, values as CFArray)
                    }
                    let access = NativeApplicationAccess(windowQuery: query)
                    let rows: [NativeApplicationAccess.Window]
                    if captured {
                        rows = try access.inputBoundary(
                            fixture.owner, nativeWindows: [], contentRoot: fixture.document, required: [fixture.document]).windows
                    } else {
                        rows = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
                    }
                    XCTAssertTrue(roleFailed && refreshed)
                    let peer = try XCTUnwrap(rows.first { $0.element == other })
                    XCTAssertEqual(peer.modal, fresh ? false : original == .modal ? true : nil,
                                   "captured=\(captured) \(original) \(reply)")
                    let sheet = rows.first { $0.element == fixture.sheet }
                    XCTAssertEqual(sheet?.parent, !fresh && original == .sheet ? peer.ref : nil)
                    let graph = NativeWindowBoundary.inputWindows(rows, native: [])
                    let blocked = try NativeWindowBoundary.blocked(root: peer.ref, target: peer.ref, windows: graph)
                    XCTAssertEqual(blocked.count, !fresh && original == .sheet ? 1 : 0)
                    let root = try XCTUnwrap(rows.first { $0.element == fixture.document })
                    let global = try NativeWindowBoundary.blocked(root: root.ref, target: root.ref, windows: graph)
                    XCTAssertEqual(global, !fresh && original == .modal ? [peer.ref] : [],
                                   "captured=\(captured) \(original) \(reply)")
                }
            }
        }
    }

    func testOtherRootRoleFallbackStillReadsCurrentModalAndSheets() throws {
        for short in [false, true] {
            let fixture = Catalogue(count: 2)
            let other = fixture.documents[1]
            var query = fixture.query()
            let attr = query.attribute
            var changed = false, batches = 0
            query.attribute = { node, key in
                if node == other, key == kAXRoleAttribute { changed = true }
                if node == fixture.sheet, key == kAXParentAttribute { return other }
                if node == other, changed {
                    if key == kAXModalAttribute { return kCFBooleanTrue }
                    if key == "AXSheets" { return [fixture.sheet] as CFArray }
                }
                return attr(node, key)
            }
            query.batch = { node, fields in
                if node == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
                if node != other { return (.success, [node == fixture.sheet, []] as CFArray) }
                batches += 1
                if fields.count == 4 {
                    if short { return (.success, [kAXUnknownRole] as CFArray) }
                    return (.success, [kAXUnknownRole, false, [], fixture.app] as CFArray)
                }
                return (.success, [changed, changed ? [fixture.sheet] : []] as CFArray)
            }
            let windows = try NativeApplicationAccess(windowQuery: query).windows(
                fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
            XCTAssertTrue(changed)
            let window = try XCTUnwrap(windows.first { $0.element == other })
            XCTAssertEqual(window.modal, true)
            XCTAssertEqual(windows.first { $0.element == fixture.sheet }?.parent, window.ref)
            if short { XCTAssertEqual(batches, 1) }
        }
    }

    func testFallbackGetterCanRevealAnOwnerChangeBeforeSiblingExpansion() throws {
        let fixture = Catalogue(count: 2)
        let other = fixture.documents[1]
        let anchor = AXUIElementCreateApplication(1311)
        var query = fixture.query()
        let attr = query.attribute, element = query.element
        var moved = false
        query.attribute = { node, key in
            if node == other, key == kAXModalAttribute { moved = true }
            if moved, node == other, key == kAXParentAttribute { return fixture.document }
            if node == anchor, key == kAXRoleAttribute { return kAXGroupRole as CFString }
            return attr(node, key)
        }
        query.element = { node, key in
            if moved, node == other, key == kAXParentAttribute { return fixture.document }
            return element(node, key)
        }
        query.batch = { node, fields in
            if node == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
            if node != other { return (.success, [node == fixture.sheet, []] as CFArray) }
            if fields.count == 2 { return (.success, ["unknown", []] as CFArray) }
            return (.success, [kAXWindowRole, "unknown", [], fixture.app] as CFArray)
        }
        query.relations.count = { node, _ in (.success, node == other || node == anchor ? 1 : 0) }
        query.relations.range = { node, _, _ in (.success, [node == other ? anchor : fixture.sheet] as CFArray) }
        let windows = try NativeApplicationAccess(windowQuery: query).windows(
            fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
        XCTAssertTrue(moved)
        let owned = try XCTUnwrap(windows.first { $0.element == other })
        XCTAssertEqual(owned.parent, windows.first?.ref)
        XCTAssertEqual(windows.first { $0.element == fixture.sheet }?.parent, owned.ref)
    }

    func testWindowPacketsUseOnlyRequestedFieldsAndKeepTheNextSheetLive() throws {
        let rootKeys = [kAXFocusedWindowAttribute, kAXMainWindowAttribute]
        let focusKeys = [kAXWindowsAttribute, kAXFocusedUIElementAttribute]
        let boundaryKeys = [kAXModalAttribute, "AXSheets"]
        let otherKeys = [kAXRoleAttribute] + boundaryKeys + [kAXParentAttribute]
        for count in [1, 12, 32] {
            let fixture = Catalogue(count: count)
            var query = fixture.query()
            var calls = [[String]](), singles = [String]()
            let attribute = query.attribute
            query.attribute = { element, key in
                if (rootKeys + boundaryKeys).contains(key) { singles.append(key) }
                return attribute(element, key)
            }
            query.batch = { element, fields in
                calls.append(fields)
                if fields == focusKeys { return (.success, [fixture.documents, fixture.field] as CFArray) }
                if element == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
                let sheets = element == fixture.document && fixture.attached ? [fixture.sheet] : []
                if fields == otherKeys { return (.success, [kAXWindowRole, false, sheets, fixture.app] as CFArray) }
                return (.success, [element == fixture.sheet, sheets] as CFArray)
            }
            let access = NativeApplicationAccess(windowQuery: query)
            func admission() throws -> [NativeApplicationAccess.Window] {
                try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
            }
            let original = try admission()
            XCTAssertEqual(original.map(\.element), fixture.documents)
            XCTAssertEqual(calls, [rootKeys, focusKeys, boundaryKeys] + Array(repeating: otherKeys, count: count - 1))
            XCTAssertTrue(singles.isEmpty)
            XCTAssertTrue(fixture.metadata.isEmpty)
            fixture.attached = true
            let updated = try admission()
            let sheet = try XCTUnwrap(updated.first { $0.element == fixture.sheet })
            XCTAssertEqual(sheet.parent, original.first?.ref)
            XCTAssertEqual(sheet.modal, true)
            XCTAssertEqual(calls.count, 2 * (2 + count) + 1)
            XCTAssertTrue(singles.isEmpty)
        }
    }

    func testInputWindowHelperPairsOnlyItsExistingSheetAndChildArrays() throws {
        let fixture = Catalogue()
        var noValue = AXError.noValue, unavailable = AXError.cannotComplete
        let absent = try XCTUnwrap(AXValueCreate(.axError, &noValue))
        let failed = try XCTUnwrap(AXValueCreate(.axError, &unavailable))
        let fields = ["AXSheets", kAXChildrenAttribute]
        for (status, payload, expected, expectedSingle) in [
            (AXError.success, [[fixture.sheet], [fixture.field]] as CFArray, [fixture.sheet, fixture.field], []),
            (.success, [absent, [fixture.field]] as CFArray, [fixture.field], []),
            (.success, [failed, [fixture.field]] as CFArray, [fixture.sheet, fixture.field], ["AXSheets"]),
            (.success, [[fixture.sheet], [fixture.field, "alien"]] as CFArray, [fixture.sheet, fixture.field],
             [kAXChildrenAttribute]),
            (.success, [[fixture.sheet]] as CFArray, [fixture.sheet, fixture.field], fields),
            (.cannotComplete, [] as CFArray, [fixture.sheet, fixture.field], fields)
        ] {
            var packets = [[String]](), singles = [String]()
            let candidates = WindowGeometry.attachedSurfaceCandidates(fixture.document, batch: { element, keys in
                XCTAssertEqual(element, fixture.document)
                packets.append(keys)
                return (status, payload)
            }, attribute: { element, key in
                XCTAssertEqual(element, fixture.document)
                singles.append(key)
                return key == "AXSheets" ? [fixture.sheet] as CFArray : ["alien", fixture.field] as CFArray
            })
            XCTAssertEqual(packets, [fields])
            XCTAssertEqual(singles, expectedSingle)
            XCTAssertEqual(candidates, expected)
        }
        var singles = [String]()
        let live = WindowGeometry.attachedSurfaceCandidates(fixture.document, batch: nil, attribute: { _, key in
            singles.append(key)
            return key == "AXSheets" ? [fixture.sheet] as CFArray : [fixture.field] as CFArray
        })
        XCTAssertEqual(singles, fields)
        XCTAssertEqual(live, [fixture.sheet, fixture.field])
    }

    func testInputFallbackUsesLiveSheetEvidenceWithoutBlockingAnUnrelatedWindow() throws {
        enum Change: CaseIterable { case opens, disappears, unavailable, malformed, partial }
        func check(_ purpose: NativeWindowQueryPurpose, _ failed: String, _ change: Change, captured: Bool) throws {
            let fixture = Catalogue(count: 2)
            let document = fixture.document, sheet = fixture.sheet
            var changed = false, sheetReads = 0
            let historical = captured && (change == .unavailable || change == .malformed)
            var query = fixture.query()
            let attr = query.attribute, read = query.read
            func scalar(_ node: AXUIElement, _ key: String) -> AXRead<CFTypeRef>? {
                guard node == document else { return nil }
                if key == failed { changed = true }
                if key == kAXModalAttribute { return .value(kCFBooleanFalse) }
                guard key == "AXSheets" else { return nil }
                XCTAssertTrue(changed)
                sheetReads += 1
                switch change {
                case .opens: return .value([sheet] as CFArray)
                case .disappears: return .value([] as CFArray)
                case .unavailable: return .unavailable(.cannotComplete)
                case .malformed: return .value(["unknown"] as CFArray)
                case .partial: return .value([sheet, "bad"] as CFArray)
                }
            }
            query.attribute = { node, key in
                if let value = scalar(node, key) { return value.value }
                return attr(node, key)
            }
            query.read = { node, key in
                if historical, node == sheet {
                    if key == kAXParentAttribute { return .value(document) }
                    if key == kAXModalAttribute { return .value(kCFBooleanTrue) }
                }
                return scalar(node, key) ?? read(node, key)
            }
            // The sheet is not in AXWindows, AXChildren or the focus path.
            query.relations.count = { _, _ in (.success, 0) }
            query.batch = { node, fields in
                if node == fixture.app { return (.success, [document, document] as CFArray) }
                let slots: [CFTypeRef] = fields.map { key in
                    if node == document && (key == failed || (captured && key == "AXSheets")) { return NSNull() }
                    switch key {
                    case kAXModalAttribute: return node == sheet || node == document ? kCFBooleanTrue : kCFBooleanFalse
                    case "AXSheets": return node == document && change != .opens && change != .partial ? [sheet] as CFArray : [] as CFArray
                    case kAXParentAttribute: return node == sheet ? document : fixture.app
                    case kAXRoleAttribute: return (node == sheet ? kAXSheetRole : kAXWindowRole) as CFString
                    default: return "Document" as CFString
                    }
                }
                return (.success, slots as CFArray)
            }
            let access = NativeApplicationAccess(windowQuery: query)
            let windows: [NativeApplicationAccess.Window]
            if captured {
                // The split pointer path has no early AXSheets slot. Retain a
                // real earlier observation when the first current list fails.
                let hint = NativeApplicationReader.ModalHint(
                    identity: .init(window: "saved", element: sheet, native: nil, isSheet: true), nativePresence: nil)
                let boundary = try access.inputBoundary(fixture.owner, nativeWindows: [], contentRoot: document,
                                                        required: [document], modalHints: historical ? [hint] : [])
                XCTAssertEqual(boundary.unresolvedModalHints, historical ? ["saved"] : [])
                windows = boundary.windows
            } else {
                var issues = [String]()
                windows = try access.windows(fixture.owner, contentRoot: document, purpose: purpose,
                                             reportIssue: { issues.append($0.detail) })
                XCTAssertEqual(issues.contains("AXSheets malformed"), change == .partial || change == .malformed)
            }
            XCTAssertTrue(changed)
            XCTAssertEqual(sheetReads, historical ? 2 : 1)
            let owner = try XCTUnwrap(windows.first { $0.element == document })
            let other = try XCTUnwrap(windows.first { $0.element == fixture.documents[1] })
            XCTAssertEqual(owner.modal, false)
            let graph = NativeWindowBoundary.inputWindows(windows, native: [])
            XCTAssertEqual(try NativeWindowBoundary.blocked(root: other.ref, target: other.ref, windows: graph), [])
            let blocked = try NativeWindowBoundary.blocked(root: owner.ref, target: owner.ref, windows: graph)
            if historical {
                XCTAssertFalse(windows.contains(where: { $0.element == sheet }))
            } else if change == .disappears {
                XCTAssertEqual(blocked, [])
            } else if let child = windows.first(where: { $0.element == sheet }) {
                XCTAssertEqual(child.parent, owner.ref)
                XCTAssertEqual(blocked, [child.ref])
            } else {
                XCTFail("lost the declared sheet after \(failed)")
            }
        }
        for change in Change.allCases {
            for captured in [false, true] where !captured || change != .partial {
                try check(.inputValidation, kAXModalAttribute, change, captured: captured)
            }
            for key in [kAXTitleAttribute, kAXSubroleAttribute, kAXModalAttribute] {
                try check(.menuInputValidation, key, change, captured: false)
            }
        }
    }

    func testWindowPacketFallbackIsPerFieldAndKeepsAllModalEvidence() throws {
        let fixture = Catalogue()
        fixture.attached = true
        let keys = [kAXSubroleAttribute, kAXTitleAttribute, kAXModalAttribute, "AXSheets"]
        var missing = AXError.cannotComplete
        let failed = try XCTUnwrap(AXValueCreate(.axError, &missing))
        for (status, payload, expected) in [
            (AXError.success, [kAXDialogSubrole, "Document", failed, [fixture.sheet]] as CFArray, [kAXModalAttribute]),
            (.success, [kAXDialogSubrole, "Document", false, ["malformed"]] as CFArray, ["AXSheets"]),
            (.success, [kAXDialogSubrole, "Document", [fixture.sheet], false] as CFArray,
             [kAXModalAttribute, "AXSheets"]),
            (.success, [false] as CFArray, keys), (.cannotComplete, [] as CFArray, keys)
        ] {
            var calls = [[String]](), singles = [String]()
            var query = fixture.query()
            let attribute = query.attribute
            query.attribute = { element, key in
                if element == fixture.document && keys.contains(key) { singles.append(key) }
                return attribute(element, key)
            }
            query.batch = { element, fields in
                if element == fixture.document {
                    calls.append(fields)
                    return (status, payload)
                }
                return (.notImplemented, nil)
            }
            let windows = try NativeApplicationAccess(windowQuery: query).windows(fixture.owner)
            XCTAssertEqual(calls, [keys])
            XCTAssertEqual(singles, expected)
            let doc = try XCTUnwrap(windows.first { $0.element == fixture.document })
            let sheet = try XCTUnwrap(windows.first { $0.element == fixture.sheet })
            XCTAssertEqual(doc.title, "Document")
            XCTAssertEqual(doc.kind, "dialog")
            XCTAssertEqual(sheet.parent, doc.ref)
            XCTAssertEqual(sheet.modal, true)
        }
    }

    func testMissingBatchSheetAttributeAvoidsAnotherRoundTripButDoesNotHideLiveChildren() throws {
        let fixture = Catalogue(count: 12)
        var status = AXError.attributeUnsupported
        var calls = 0, singles = 0
        var query = fixture.query()
        let attribute = query.attribute
        query.attribute = { node, key in
            if key == "AXSheets" { singles += 1 }
            return attribute(node, key)
        }
        query.batch = { node, fields in
            if node == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
            calls += 1
            guard let failure = AXValueCreate(.axError, &status) else { return (.failure, nil) }
            if fields.count == 4 { return (.success, [kAXWindowRole, false, failure, fixture.app] as CFArray) }
            return (.success, [node == fixture.sheet, failure] as CFArray)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        func live() throws -> [NativeApplicationAccess.Window] {
            try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
        }
        XCTAssertEqual(try live().map(\.element), fixture.documents)
        XCTAssertEqual(calls, 12)
        XCTAssertEqual(singles, 0)
        status = .noValue
        fixture.attached = true
        let next = try live()
        let sheet = try XCTUnwrap(next.first { $0.element == fixture.sheet })
        XCTAssertEqual(sheet.parent, next.first?.ref)
        XCTAssertEqual(sheet.modal, true)
        XCTAssertEqual(calls, 25)
        XCTAssertEqual(singles, 0)
        // A messaging failure is unresolved. Even if child discovery is
        // incomplete, the independent sheet getter must still reach it.
        status = .cannotComplete
        query.relations.count = { _, _ in (.success, 0) }
        let retry = try NativeApplicationAccess(windowQuery: query).windows(
            fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
        XCTAssertEqual(retry.first { $0.element == fixture.sheet }?.parent, retry.first?.ref)
        XCTAssertEqual(singles, 13)
    }

    func testCapturedPointerPacketKeepsTheLiveParentAndFallsBackOnlyForUnusableLinks() throws {
        let fixture = Catalogue(count: 2)
        let other = fixture.documents[1]
        var query = fixture.query()
        let element = query.element, pid = query.pid
        var linked = 0, ordinary = [String](), short = false, foreign = false
        var owner: CFTypeRef = fixture.app
        var failedSlot: Int?, appeared = false
        query.pid = { node in
            if foreign, node == fixture.field { return (.success, fixture.owner.processIdentifier + 1) }
            return pid(node)
        }
        query.element = { node, key in
            if node == other, key == kAXParentAttribute {
                linked += 1
                if failedSlot != nil && !appeared { return fixture.app }
                return fixture.document
            }
            return element(node, key)
        }
        query.read = { node, key in
            if node == other {
                ordinary.append(key)
                if failedSlot != nil { appeared = true }
                if key == kAXModalAttribute { return .value(kCFBooleanFalse) }
                if key == "AXSheets" { return .value([] as CFArray) }
            }
            return node == fixture.app && key == kAXWindowsAttribute
                ? .value(fixture.documents as CFArray) : .unsupported
        }
        query.batch = { node, keys in
            if node == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
            var row = [CFTypeRef]()
            if keys.first == kAXRoleAttribute {
                row = [kAXWindowRole as CFString, kCFBooleanFalse]
                if node == other, failedSlot == 0 { row[1] = "unavailable" as CFString }
            } else {
                row = [[] as CFArray]
                if node == other, failedSlot == 1 { row[0] = "unavailable" as CFString }
                if node != other || !short { row.append(node == other ? owner : fixture.app) }
            }
            return (.success, row as CFArray)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        func attached() throws -> Bool? {
            let live = try access.inputBoundary(
                fixture.owner, nativeWindows: [], contentRoot: fixture.document, required: [fixture.document])
            let parent = try XCTUnwrap(live.windows.first { $0.element == fixture.document })
            let child = try XCTUnwrap(live.windows.first { $0.element == other })
            return child.parentUnknown ? nil : child.parent == parent.ref
        }
        XCTAssertEqual(try attached(), false)
        owner = fixture.document
        XCTAssertEqual(try attached(), true)
        owner = fixture.field
        XCTAssertEqual(try attached(), true)
        foreign = true
        XCTAssertNil(try attached())
        owner = other
        XCTAssertNil(try attached())
        XCTAssertEqual(linked, 0)
        owner = "bad parent" as CFString
        XCTAssertEqual(try attached(), true)
        for code in [AXError.noValue, .attributeUnsupported, .invalidUIElement, .cannotComplete] {
            var error = code
            owner = try XCTUnwrap(AXValueCreate(.axError, &error))
            XCTAssertEqual(try attached(), true)
        }
        XCTAssertEqual(linked, 5)
        XCTAssertEqual(ordinary, [])
        short = true
        XCTAssertEqual(try attached(), true)
        XCTAssertEqual(linked, 6)
        XCTAssertEqual(ordinary, ["AXSheets"])

        // A scalar retry can reveal an attachment after the early parent slot.
        short = false
        owner = fixture.app
        for slot in 0...1 {
            failedSlot = slot
            appeared = false
            linked = 0
            ordinary = []
            XCTAssertEqual(try attached(), true)
            XCTAssertTrue(appeared)
            XCTAssertEqual(linked, 1)
            XCTAssertEqual(ordinary, slot == 0 ? [kAXModalAttribute, "AXSheets"] : ["AXSheets"])
        }
    }

    func testCapturedPointerRowsRequireLiveRelationsAfterAnUnusableRole() throws {
        let fixture = Catalogue(count: 3)
        let known = fixture.documents[1], other = fixture.documents[2]
        var query = fixture.query()
        let attribute = query.attribute, element = query.element
        var role: CFTypeRef = kAXWindowRole as CFString
        var changed = false, requests = [AXUIElement]()
        query.presentedWindow = { node, _, _, roles in
            if node == known { _ = roles.read(node) { kAXWindowRole } }
            return node
        }
        query.attribute = { node, key in
            if node == other, key == kAXRoleAttribute { changed = true }
            return attribute(node, key)
        }
        query.element = { node, key in
            if changed, node == other, key == kAXParentAttribute { return fixture.document }
            return element(node, key)
        }
        query.read = { node, key in
            if node == fixture.app, key == kAXWindowsAttribute { return .value(fixture.documents as CFArray) }
            if node == other, key == kAXModalAttribute { return .value(changed ? kCFBooleanTrue : kCFBooleanFalse) }
            return .unsupported
        }
        query.batch = { node, keys in
            if node == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
            if keys.first == kAXRoleAttribute {
                requests.append(node)
                return (.success, [role, false] as CFArray)
            }
            return (.success, [[] as CFArray, changed && node == other ? fixture.document : fixture.app] as CFArray)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        func check(_ modal: Bool, line: UInt = #line) throws {
            changed = false
            requests = []
            let live = try access.inputBoundary(
                fixture.owner, nativeWindows: [], contentRoot: fixture.document, required: [fixture.document])
            let row = try XCTUnwrap(live.windows.first { $0.element == other })
            XCTAssertEqual(requests, [other], line: line)
            XCTAssertEqual(changed, modal, line: line)
            XCTAssertEqual(row.modal, modal, line: line)
            XCTAssertEqual(row.parent, modal ? live.windows.first?.ref : nil, line: line)
        }
        try check(false)
        var error = AXError.cannotComplete
        let failed = try XCTUnwrap(AXValueCreate(.axError, &error))
        for value: CFTypeRef in [kAXUnknownRole as CFString, "" as CFString, failed, fixture.field] {
            role = value
            try check(true)
        }
        role = kAXWindowRole as CFString
        try check(false)
        XCTAssertNil(fixture.roles[known])
    }

    func testCapturedPointerBoundaryReissuesMinimalPacketsAfterEveryPost() throws {
        let links = ["AXSheets", kAXParentAttribute]
        let roles = [kAXRoleAttribute, kAXModalAttribute]
        let rootKeys = [kAXFocusedWindowAttribute, kAXMainWindowAttribute]
        let focusKeys = [kAXWindowsAttribute, kAXFocusedUIElementAttribute]
        for count in [1, 12, 32] {
            let fixture = Catalogue(count: count)
            var query = fixture.query()
            var calls = [[String]](), singles = [String]()
            let read = query.read, attribute = query.attribute
            query.attribute = { node, key in
                if rootKeys.contains(key) { singles.append(key) }
                return attribute(node, key)
            }
            query.read = { node, key in
                if links.contains(key) || roles.contains(key) { singles.append(key) }
                if key == kAXModalAttribute { return .value(node == fixture.sheet ? kCFBooleanTrue : kCFBooleanFalse) }
                return read(node, key)
            }
            query.batch = { node, fields in
                calls.append(fields)
                if fields == focusKeys { return (.success, [fixture.documents, fixture.field] as CFArray) }
                if node == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
                let sheets = fixture.attached && node == fixture.document ? [fixture.sheet] : []
                let parent = node == fixture.sheet ? fixture.document : fixture.app
                if fields == roles { return (.success, [kAXWindowRole, false] as CFArray) }
                XCTAssertEqual(fields, links)
                return (.success, [sheets, parent] as CFArray)
            }
            let access = NativeApplicationAccess(windowQuery: query)
            func check() throws -> [NativeApplicationAccess.Window] {
                try access.inputBoundary(fixture.owner, nativeWindows: [], contentRoot: fixture.document,
                                         required: [fixture.document]).windows
            }
            XCTAssertEqual(try check().map(\.element), fixture.documents)
            let expected = [rootKeys, focusKeys, links] + (1..<count).flatMap { _ in [roles, links] }
            XCTAssertEqual(calls, expected)
            calls = []
            fixture.attached = true
            let next = try check()
            XCTAssertEqual(calls, expected + [links])
            XCTAssertEqual(fixture.documents.dropFirst().compactMap { fixture.roles[$0] }, [])
            XCTAssertEqual(singles, Array(repeating: kAXModalAttribute, count: 3))
            let sheet = try XCTUnwrap(next.first { $0.element == fixture.sheet })
            XCTAssertEqual(sheet.parent, next.first?.ref)
            XCTAssertEqual(sheet.modal, true)
        }
    }

    func testPointerDeclarationAndIdentityAreBothCurrentAcrossProviderCalls() throws {
        enum Mode: CaseIterable { case attachDuringID, remapDuringModal, invalidDuringModal }
        for mode in Mode.allCases {
            let fixture = Catalogue(), app = NSRunningApplication.current
            let owner = NativeProcessIdentity(pid: app.processIdentifier, parent: 0, seconds: 1,
                                              microseconds: 0, executable: "/owned-fixture")
            let live = [CGWindowID(771), 772].map { id in
                let geometry = WindowGeometry.WindowMapping(
                    id: id, pid: owner.pid, frame: CGRect(x: 25, y: 31, width: 80, height: 64),
                    title: "", width: 80, height: 64)
                return NativeWindows.Window(application: app, process: owner, mapping: geometry, onScreen: true)
            }
            var query = fixture.query()
            var exposed = false
            var bridge: CGWindowID = 771
            var idReads = 0
            // Only the direct sheet declaration identifies this document-modal.
            query.relations.count = { _, _ in (.success, 0) }
            query.nativeID = { node in
                guard node == fixture.document else { return nil }
                idReads += 1
                if mode == .attachDuringID { exposed = true }
                return bridge
            }
            let read = query.read
            query.read = { node, key in
                if key == kAXModalAttribute {
                    if node == fixture.document {
                        if mode == .invalidDuringModal { return .invalid }
                        if mode == .remapDuringModal { bridge = 772 }
                    }
                    return .value(node == fixture.sheet ? kCFBooleanTrue : kCFBooleanFalse)
                }
                if key == "AXSheets" {
                    return .value((node == fixture.document && exposed ? [fixture.sheet] : []) as CFArray)
                }
                return read(node, key)
            }
            query.batch = { node, fields in
                if node == fixture.app { return (.success, [fixture.document, fixture.document] as CFArray) }
                if mode == .remapDuringModal, node == fixture.document { bridge = 772 }
                let rows: [CFTypeRef] = fields.map { key in
                    if key == kAXRoleAttribute { return (node == fixture.sheet ? kAXSheetRole : kAXWindowRole) as CFString }
                    if key == kAXParentAttribute { return node == fixture.sheet ? fixture.document : fixture.app }
                    if key == kAXModalAttribute {
                        if node == fixture.document, mode == .invalidDuringModal { return NSNull() }
                        return node == fixture.sheet ? kCFBooleanTrue : kCFBooleanFalse
                    }
                    XCTAssertEqual(key, "AXSheets")
                    return (node == fixture.document && exposed ? [fixture.sheet] : []) as CFArray
                }
                return (.success, rows as CFArray)
            }
            let rows = try NativeApplicationAccess(windowQuery: query).inputBoundary(
                fixture.owner, nativeWindows: live, contentRoot: fixture.document, required: [fixture.document]).windows
            let document = rows.first { $0.element == fixture.document }
            switch mode {
            case .attachDuringID:
                let sheet = rows.first { $0.element == fixture.sheet }
                XCTAssertEqual(sheet?.parent, document?.ref)
                XCTAssertEqual(sheet?.modal, true)
            case .remapDuringModal:
                XCTAssertEqual(document?.nativeID, 772)
            case .invalidDuringModal:
                XCTAssertNil(document)
                XCTAssertEqual(idReads, 0)
            }
        }
    }

    func testCapturedPointerBoundaryKeepsTypedFailuresAndLiveIndependentSheets() throws {
        let fixture = Catalogue()
        var query = fixture.query()
        let read = query.read
        var status = AXError.attributeUnsupported
        var fallback = AXRead<CFTypeRef>.unavailable(.cannotComplete)
        var singles = [String](), modalReads = 0
        query.read = { node, key in
            if node == fixture.document, key == kAXModalAttribute {
                modalReads += 1
                return .value(kCFBooleanFalse)
            }
            if node == fixture.document, key == "AXSheets" {
                singles.append(key)
                return fallback
            }
            return read(node, key)
        }
        query.batch = { node, keys in
            guard node == fixture.document, let failure = AXValueCreate(.axError, &status) else {
                return (.notImplemented, nil)
            }
            XCTAssertEqual(keys, ["AXSheets", kAXParentAttribute])
            return (.success, [failure, fixture.app] as CFArray)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        func check() throws -> NativeApplicationReader.InputBoundary {
            try access.inputBoundary(fixture.owner, nativeWindows: [], contentRoot: fixture.document,
                                     required: [fixture.document])
        }
        XCTAssertNil(try check().issue)
        status = .noValue
        XCTAssertNil(try check().issue)
        XCTAssertTrue(singles.isEmpty)
        status = .cannotComplete
        XCTAssertEqual(try check().issue, "AXSheets unavailable")
        XCTAssertEqual(singles, ["AXSheets"])
        fallback = .value([fixture.sheet] as CFArray)
        let live = try check().windows
        XCTAssertEqual(live.first { $0.element == fixture.sheet }?.parent, live.first?.ref)
        XCTAssertEqual(singles, ["AXSheets", "AXSheets"])
        XCTAssertEqual(modalReads, 4)
    }

    func testUnsupportedWindowBatchesSkipVisualAndKeyboardAndFallBackOncePerCollection() throws {
        let fixture = Catalogue(count: 32)
        var rowCalls = 0, rootCalls = 0
        var query = fixture.query()
        query.batch = { element, _ in
            if element == fixture.app { rootCalls += 1 } else { rowCalls += 1 }
            return (.notImplemented, nil)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        _ = try access.windows(fixture.owner, profile: .visual)
        _ = try access.inputBoundary(
            fixture.owner, nativeWindows: [], contentRoot: fixture.document,
            required: [fixture.document], modalHints: [], expandMissingRequired: false)
        XCTAssertEqual(rootCalls, 0)
        XCTAssertEqual(rowCalls, 0)
        let captured = try access.inputBoundary(
            fixture.owner, nativeWindows: [], contentRoot: fixture.document, required: [fixture.document])
        XCTAssertEqual(captured.windows.map(\.element), fixture.documents)
        XCTAssertEqual(rootCalls, 1)
        XCTAssertEqual(rowCalls, 1)
        for expected in [2, 3] {
            let live = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
            XCTAssertEqual(live.map(\.element), fixture.documents)
            XCTAssertEqual(rootCalls, expected)
            XCTAssertEqual(rowCalls, expected)
        }
    }

    func testCancelledWindowPacketCannotFallThroughToLegacyGettersOrAnotherRoot() async throws {
        let fixture = Catalogue(count: 2)
        var calls = 0
        var query = fixture.query()
        query.batch = { _, _ in
            calls += 1
            withUnsafeCurrentTask { $0?.cancel() }
            return (.cannotComplete, nil)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let cancelled = Task { @MainActor in
            do {
                _ = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
                XCTFail("A cancelled batch cannot supply a window graph")
            } catch is CancellationError {}
        }
        try await cancelled.value
        XCTAssertEqual(calls, 1)
        XCTAssertTrue(fixture.roles.isEmpty)
    }

    func testPointerFrontierSamplesOnlyOtherDeclaredWindowLengthsAndKeepsTheLiveChild() throws {
        let fixture = Catalogue(count: 6)
        let docs = fixture.documents, owner = docs[4], sheet = fixture.sheet
        enum Sample: CaseIterable { case initial, replacement, grown, keyboard, visual, unbound, next }
        var sample = Sample.initial
        var query = fixture.query()
        let element = query.element
        query.element = { node, key in
            if node == sheet && key == kAXParentAttribute { return owner }
            return element(node, key)
        }
        var calls = [AXUIElement: [String]]()
        query.relations.count = { node, _ in
            calls[node, default: []].append("count")
            guard docs.contains(node) else { return (.success, 0) }
            return (.success, node == owner && sample == .grown ? 2 : 1)
        }
        query.relations.range = { node, _, requested in
            calls[node, default: []].append("read \(requested)")
            var values = [fixture.field]
            if node == owner {
                if sample == .grown { values.append(sheet) }
                else if sample != .initial { values = [sheet] }
            }
            return (.success, Array(values.prefix(requested)) as CFArray)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let full = ["count", "read 1", "count"], sized = ["read 1", "count"]
        for mode in Sample.allCases {
            sample = mode
            calls.removeAll()
            if mode == .visual {
                _ = try access.windows(fixture.owner, contentRoot: docs[0], profile: .visual)
                for doc in docs { XCTAssertEqual(calls[doc], full) }
                continue
            }
            let boundary = try access.inputBoundary(
                fixture.owner, nativeWindows: [], contentRoot: mode == .unbound ? nil : docs[0],
                required: [docs[0], docs[3]], expandMissingRequired: mode != .keyboard)
            let input = boundary.windows
            XCTAssertEqual(input.map(\.element), mode == .initial ? docs : docs + [sheet])
            if mode != .initial {
                let parent = try XCTUnwrap(input.first { $0.element == owner })
                let child = try XCTUnwrap(input.first { $0.element == sheet })
                XCTAssertEqual(child.parent, parent.ref)
                XCTAssertEqual(child.modal, true)
            }
            for d in docs.prefix(4) { XCTAssertEqual(calls[d], full, "\(mode)") }
            let enabled = mode != .keyboard && mode != .unbound
            let growth = ["read 1", "count", "read 2", "count"]
            XCTAssertEqual(calls[owner], enabled ? (mode == .grown ? growth : sized) : full, "\(mode)")
            XCTAssertEqual(calls[docs[5]], enabled && mode != .grown ? sized : full, "\(mode)")
        }
    }

    func testPeerChildrenRequestOnlyARepeatedLengthAndVerifyEachWindowIndependently() throws {
        let fixture = Catalogue(count: 5)
        let first = fixture.documents[1], second = fixture.documents[2]
        let third = fixture.documents[3], last = fixture.documents[4]
        var query = fixture.query()
        let attribute = query.attribute
        query.attribute = { node, key in
            if node == fixture.sheet, key == kAXParentAttribute { return third }
            return attribute(node, key)
        }
        var calls = [AXUIElement: [String]]()
        query.relations.count = { node, _ in
            calls[node, default: []].append("count")
            return (.success, fixture.documents.contains(node) ? 1 : 0)
        }
        query.relations.range = { node, _, length in
            calls[node, default: []].append("range \(length)")
            return (.success, [node == third ? fixture.sheet : fixture.field] as CFArray)
        }
        let access = NativeApplicationAccess(windowQuery: query)
        let full = ["count", "range 1", "count"]
        for purpose in [NativeWindowQueryPurpose.inputValidation, .observation, .menuInputValidation, .inputValidation] {
            calls.removeAll()
            let rows = try access.windows(fixture.owner, contentRoot: fixture.document, purpose: purpose)
            XCTAssertEqual(rows.map(\.element), fixture.documents + [fixture.sheet])
            XCTAssertEqual(rows.last?.parent, rows[3].ref)
            XCTAssertEqual(rows.last?.modal, true)
            XCTAssertEqual(calls[fixture.document], full)
            XCTAssertEqual(calls[first], full)
            XCTAssertEqual(calls[second], full)
            let expected = purpose == .inputValidation ? ["range 1", "count"] : full
            XCTAssertEqual(calls[third], expected)
            XCTAssertEqual(calls[last], expected)
        }
    }

    func testPeerGrowthOrUnusablePrefixCannotHideALiveSheetOrKeepProbingOtherWindows() throws {
        let fixture = Catalogue(count: 5)
        let first = fixture.documents[1], second = fixture.documents[2]
        let third = fixture.documents[3], last = fixture.documents[4]
        for probe in [(AXError.illegalArgument, CFArray?.none), (.cannotComplete, nil), (.success, [] as CFArray),
                      (.success, ["invalid"] as CFArray), (.success, [fixture.field] as CFArray)] {
            var calls = [AXUIElement: [String]]()
            var query = fixture.query()
            let attribute = query.attribute
            query.attribute = { node, key in
                if node == fixture.sheet, key == kAXParentAttribute { return third }
                return attribute(node, key)
            }
            query.relations.count = { node, _ in
                calls[node, default: []].append("count")
                if node == third { return (.success, 2) }
                return (.success, fixture.documents.contains(node) ? 1 : 0)
            }
            query.relations.range = { node, _, length in
                calls[node, default: []].append("range \(length)")
                if node == third {
                    if length < 2 { return probe }
                    return (.success, [fixture.field, fixture.sheet] as CFArray)
                }
                return (.success, [fixture.field] as CFArray)
            }
            let rows = try NativeApplicationAccess(windowQuery: query).windows(
                fixture.owner, contentRoot: fixture.document, purpose: .inputValidation)
            XCTAssertEqual(rows.map(\.element), fixture.documents + [fixture.sheet])
            XCTAssertEqual(rows.last?.parent, rows[3].ref)
            XCTAssertEqual(rows.last?.modal, true)
            XCTAssertEqual(calls[first], ["count", "range 1", "count"])
            XCTAssertEqual(calls[second], ["count", "range 1", "count"])
            XCTAssertEqual(calls[third], ["range 1", "count", "range 2", "count"])
            XCTAssertEqual(calls[last], ["count", "range 1", "count"])
        }
    }

    func testPeerPrefixNeedsTypedChildrenAndAFreshCountWithinBudget() throws {
        enum Probe: CaseIterable { case wrongType, excessive, unavailable, invalid, expired }
        let fixture = Catalogue(count: 4)
        for probe in Probe.allCases {
            var requests = [String]()
            var canRead = true
            let reader = AXRelationReader(api: .init(
                count: { _, _ in
                    requests.append("count")
                    if probe == .unavailable && requests.first == "range" { return (.cannotComplete, 0) }
                    return (.success, 1)
                },
                range: { node, _, length in
                    XCTAssertEqual(length, 1)
                    requests.append("range")
                    if node != fixture.documents[3] { return (.success, [fixture.field] as CFArray) }
                    if requests.first == "range", requests.count == 1 {
                        switch probe {
                        case .wrongType: return (.success, ["bad"] as CFArray)
                        case .excessive: return (.success, [fixture.field, fixture.sheet] as CFArray)
                        case .invalid: return (.invalidUIElement, nil)
                        case .expired: canRead = false
                        case .unavailable: break
                        }
                        return (.success, [fixture.field] as CFArray)
                    }
                    return (.success, [fixture.sheet] as CFArray)
                },
                single: { _, _ in
                    requests.append("single")
                    return (.success, [fixture.sheet] as CFTypeRef)
                }))
            func read(_ index: Int) throws -> AXRelationReader.Result {
                try reader.read(fixture.documents[index], source: "peer", property: kAXChildrenAttribute,
                                limit: 32, preferPeerLength: true, withinBudget: { canRead })
            }
            _ = try read(1)
            XCTAssertEqual(requests, ["count", "range", "count"])
            requests.removeAll()
            _ = try read(2)
            XCTAssertEqual(requests, ["count", "range", "count"])
            requests.removeAll()
            let result = try read(3)
            switch probe {
            case .invalid, .expired:
                guard case .failure = result else { return XCTFail("stale probe exposed a child") }
                XCTAssertEqual(requests, ["range"])
            case .wrongType, .excessive, .unavailable:
                guard case .page(let current) = result else { return XCTFail("missing current child") }
                XCTAssertEqual(current.prefix, [fixture.sheet])
                XCTAssertEqual(requests, probe == .unavailable
                               ? ["range", "count", "single"] : ["range", "count", "range", "count"])
            }
        }
    }

    func testPeerLengthUsesOnlyIndependentDocumentWindows() throws {
        enum Link: CaseIterable { case first, later, unknown }
        for link in Link.allCases {
            for pointer in [false, true] {
                let fixture = Catalogue(count: 7)
                let docs = fixture.documents
                let child = docs[link == .first ? 1 : 3]
                let owner = docs[6], sheet = fixture.sheet
                let secondField = AXUIElementCreateApplication(2002)
                var query = fixture.query()
                let element = query.element, attribute = query.attribute
                var parentReads = [AXUIElement: Int]()
                query.element = { node, key in
                    if key == kAXParentAttribute {
                        parentReads[node, default: 0] += 1
                        if node == child { return link == .unknown ? nil : owner }
                        if node == sheet { return child }
                    }
                    return element(node, key)
                }
                query.attribute = { node, key in
                    if key == kAXRoleAttribute, node == secondField { return kAXTextFieldRole as CFString }
                    if key == kAXParentAttribute {
                        if node == child { return link == .unknown ? nil : owner }
                        if node == sheet { return child }
                    }
                    return attribute(node, key)
                }
                var requests = [AXUIElement: [String]]()
                query.relations.count = { node, _ in
                    requests[node, default: []].append("count")
                    return (.success, docs.contains(node) ? (node == child ? 1 : 2) : 0)
                }
                query.relations.range = { node, _, requested in
                    requests[node, default: []].append("read \(requested)")
                    let values = node == child ? [sheet] : [fixture.field, secondField]
                    return (.success, Array(values.prefix(requested)) as CFArray)
                }
                let reader = NativeApplicationAccess(windowQuery: query)
                let rows = try pointer
                    ? reader.inputBoundary(fixture.owner, nativeWindows: [], contentRoot: docs[0], required: [docs[0]]).windows
                    : reader.windows(fixture.owner, contentRoot: docs[0], purpose: .inputValidation)
                let parent = try XCTUnwrap(rows.first { $0.element == child })
                let modal = try XCTUnwrap(rows.first { $0.element == sheet })
                XCTAssertEqual(modal.parent, parent.ref)
                XCTAssertEqual(modal.modal, true)
                XCTAssertEqual(requests[child], ["count", "read 1", "count"], "\(pointer) \(link)")
                let peers = docs.dropFirst().filter { $0 != child }
                for (index, peer) in peers.enumerated() {
                    let expected = index < 2 ? ["count", "read 2", "count"] : ["read 2", "count"]
                    XCTAssertEqual(requests[peer], expected, "\(pointer) \(link) \(index)")
                }
                // Reuse the already observed parent. Classification must not add an AX query.
                XCTAssertEqual(parentReads[child], pointer ? 1 : 2)
                for doc in peers where doc != owner { XCTAssertEqual(parentReads[doc], 1) }
            }
        }
    }

    func testPeerLengthMismatchOrShortBudgetNeverTriggersAnExtraRead() throws {
        let fixture = Catalogue(count: 5)
        for (first, second, limit) in [(1, 2, 3), (2, 1, 3), (2, 2, 1), (0, 1, 3)] {
            let sizes = [first, second, 2, 2, 1]
            var requests = [String]()
            let reader = AXRelationReader(api: .init(
                count: { node, _ in
                    requests.append("count")
                    return (.success, sizes[fixture.documents.firstIndex(of: node)!])
                },
                range: { _, _, length in
                    requests.append("range")
                    return (.success, Array([fixture.field, fixture.sheet].prefix(length)) as CFArray)
                }))
            for index in sizes.indices {
                requests.removeAll()
                _ = try reader.read(fixture.documents[index], source: "peer", property: kAXChildrenAttribute,
                                    limit: index == 2 ? limit : 3, preferPeerLength: true)
                XCTAssertEqual(requests, sizes[index] > 0 ? ["count", "range", "count"] : ["count"])
            }
        }
    }

    func testDeclaringTheOtherDocumentAfterAKeyWindowHint() async throws {
        let fixture = Catalogue(count: 2), pid = NSRunningApplication.current.processIdentifier
        let process = NativeProcessIdentity(pid: pid, parent: 0, seconds: 100,
                                            microseconds: 0, executable: "/fixture")
        let native = fixture.documents.enumerated().map { offset, document in
            let id = CGWindowID(710 + offset)
            fixture.ids[document] = id
            let mapping = WindowGeometry.WindowMapping(
                id: id, pid: pid, frame: CGRect(x: 20 + offset * 10, y: 30, width: 80, height: 90),
                title: "Document", width: 80, height: 90)
            return NativeWindows.Window(application: fixture.owner, process: process, mapping: mapping,
                                        onScreen: true, level: 0)
        }
        var query = fixture.query()
        var hasDeclared = false
        let read = query.read
        query.read = { node, key in
            if node == fixture.app, key == kAXWindowsAttribute, !hasDeclared { return .value([] as CFArray) }
            return read(node, key)
        }
        let state = NativeDesktopState(applications: NativeApplicationAccess(windowQuery: query),
                                      appSelections: AppSelections(validateOwner: { _ in }))
        var catalogues = 0, optIns = 0, registrations = 0
        let directory = NativeDirectory(state: state, session: "read", windowServices: .init(
            observationTime: { 100_220 }, locate: { _ in fixture.owner },
            listIfAvailable: { _ in catalogues += 1; return native }, trusted: { true },
            activate: { _ in optIns += 1; return .init(kind: .unsupported) },
            focusedWindow: { _ in fixture.document },
            registerRoot: { _, _, _ in registrations += 1; return "node-\(registrations)" },
            owner: { _ in }, process: { _ in process }, parents: { _ in [:] },
            published: { _, _ in hasDeclared = true; return true }))
        let result = try await directory.collectSurfaces(
            "instance:startup", profile: .accessibility, deadline: ProcessInfo.processInfo.systemUptime + 2)
        let rows = try XCTUnwrap(result["surfaces"] as? [[String: Any]])
        XCTAssertEqual(rows.count, 2)
        XCTAssertTrue(rows.allSatisfy { $0["accessibility"] as? Bool == true })
        XCTAssertEqual(optIns, 1)
        XCTAssertEqual(catalogues, 2)
        XCTAssertEqual(registrations, 2)
    }
}
