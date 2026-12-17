// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

// Most receiver fixtures supply only observed rows. A missing row in those fixtures has unknown coverage.
extension NativePointerRecipient.Queries {
    var mapping: @MainActor (CGWindowID) -> NativeInputWindowQuery.CatalogueWindow? {
        get { { [catalogue] in catalogue($0).window } }
        set { catalogue = { newValue($0).map(NativePointerRecipient.CatalogueAddress.present) ?? .unavailable } }
    }
}

final class NativePointerRecipientTests: XCTestCase {
    @MainActor func testHeldDragValidatesEachLiveProcessAndOneWindowPerEvent() throws {
        func owner(_ pid: pid_t, since: UInt64 = 1) -> NativeProcessIdentity {
            .init(pid: pid, parent: 1, seconds: since, microseconds: 0, executable: "/owner")
        }
        let host = owner(101)
        for receiver in [host, owner(202)] {
            let original = WindowGeometry.WindowMapping(
                id: 21, pid: receiver.pid, frame: CGRect(x: 10, y: 20, width: 280, height: 180),
                title: nil, width: 560, height: 360)
            var calls = [pid_t](), windows = 0
            var moved = original.frame, pid = receiver.pid
            var replaced: pid_t?
            func readWindow(_ id: CGWindowID) -> [String: Any] {
                XCTAssertEqual(id, original.id)
                windows += 1
                return [kCGWindowNumber as String: id, kCGWindowOwnerPID as String: pid,
                        kCGWindowBounds as String: moved.dictionaryRepresentation]
            }
            @MainActor func sample() throws -> WindowGeometry.WindowMapping {
                try NativeAppDragUnit.validateReceiver(original, hostProcess: host, receiverProcess: receiver,
                    readProcess: { calls.append($0); return owner($0, since: replaced == $0 ? 2 : 1) },
                    readWindow: readWindow)
            }
            let expected = host == receiver ? [host.pid] : [host.pid, receiver.pid]
            XCTAssertEqual(try sample().frame, original.frame)
            moved.origin.x += 20
            XCTAssertEqual(try sample().frame, moved)
            XCTAssertEqual(calls, expected + expected)
            XCTAssertEqual(windows, 2)
            for process in expected {
                replaced = process
                XCTAssertThrowsError(try sample()) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
            }
            replaced = nil
            pid = 303
            XCTAssertThrowsError(try sample()) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
        }
    }

    @MainActor private func serviceReads(
        linked: @escaping () -> AXUIElement?, declared: @escaping () -> [AXUIElement] = { [] },
        frame: @escaping (AXUIElement) -> CGRect?
    ) -> @MainActor (TimeInterval) -> NativeHostedPointerContent.Reads {
        { deadline in
            var reads = NativeHostedPointerContent.Reads(deadline: deadline)
            reads.timeout = { _, _ in .success }
            reads.process = { _ in 202 }
            reads.attribute = { element, key in
                switch key {
                case kAXWindowAttribute: return linked()
                case kAXRoleAttribute: return kAXWindowRole as CFString
                case kAXPositionAttribute:
                    guard var origin = frame(element)?.origin else { return nil }
                    return AXValueCreate(.cgPoint, &origin)
                case kAXSizeAttribute:
                    guard var size = frame(element)?.size else { return nil }
                    return AXValueCreate(.cgSize, &size)
                default: return nil
                }
            }
            reads.children = { root, key, _ in
                XCTAssertTrue(CFEqual(root, AXUIElementCreateApplication(202)))
                XCTAssertEqual(key, kAXWindowsAttribute)
                return declared()
            }
            return reads
        }
    }

    @MainActor func testWithdrawnWindowWithoutPointHitChecksOnlyBeforeTheBusinessPress() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 200, height: 100),
                                                title: nil, width: 200, height: 100)
        let point = CGPoint(x: 20, y: 20), window = AXUIElementCreateApplication(1)
        var query = NativePointerRecipient.Queries(), reads = 0, reason: String?
        query.hit = { _, _ in nil }
        query.actualPID = { _ in host.pid }
        func readWithdrawal(_ mapping: WindowGeometry.WindowMapping, _ retained: AXUIElement?, _ declared: CGWindowID?) -> String? {
            XCTAssertEqual(declared, host.id)
            XCTAssertEqual(mapping.id, host.id)
            XCTAssertEqual(mapping.pid, host.pid)
            XCTAssertTrue(retained.map { CFEqual($0, window) } == true)
            reads += 1
            return reason
        }
        let click = try NativePointerRecipient.resolve(host, nativeWindow: window, element: nil, at: point,
                                                       using: query, singleLeftClick: true)
        XCTAssertEqual(reads, 0)
        try click.requireCapturedPressSurface(declaredWindow: host.id, readWithdrawal: readWithdrawal)
        for withdrawal in ["the application is hidden", "the window is minimized"] {
            reason = withdrawal
            XCTAssertThrowsError(try click.requireCapturedPressSurface(declaredWindow: host.id, readWithdrawal: readWithdrawal)) {
                XCTAssertEqual(($0 as? DriverError)?.code, .inputUnavailable)
            }
        }
        XCTAssertEqual(reads, 3)
        XCTAssertTrue(click.canRelease(using: query))
        XCTAssertEqual(try click.validate(host: host, using: query).id, host.id)
        let addressed = try NativePointerRecipient.resolve(host, nativeWindow: window, element: window, at: point,
                                                           using: query, singleLeftClick: true)
        try addressed.requireCapturedPressSurface(declaredWindow: host.id, readWithdrawal: readWithdrawal)
        XCTAssertEqual(try click.validate(host: host, pressPoint: point, using: query).id, host.id)
        XCTAssertEqual(reads, 3)
    }

    @MainActor func testVisualRecipientKeepsOriginalWindowWhenNoAXLeafIsAvailable() throws {
        let host = WindowGeometry.WindowMapping(
            id: 11, pid: 101, frame: CGRect(x: 20, y: 40, width: 300, height: 200),
            title: nil, width: 600, height: 400)
        var query = NativePointerRecipient.Queries()
        query.hit = { _, _ in nil }
        let recipient = try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: nil, at: CGPoint(x: 100, y: 120), using: query)
        let moved = WindowGeometry.WindowMapping(
            id: host.id, pid: host.pid, frame: host.frame.offsetBy(dx: 0, dy: 20),
            title: nil, width: host.width, height: host.height)
        XCTAssertEqual(try recipient.validate(host: moved, using: query).frame, moved.frame)
        for (id, pid) in [(CGWindowID(12), host.pid), (host.id, pid_t(102))] {
            let other = WindowGeometry.WindowMapping(
                id: id, pid: pid, frame: moved.frame, title: nil, width: host.width, height: host.height)
            XCTAssertThrowsError(try recipient.validate(host: other, using: query)) {
                XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
            }
            let release = recipient.releaseWindow(host: other, lastConfirmed: host, using: query)
            XCTAssertEqual(release.id, host.id)
            XCTAssertEqual(release.pid, host.pid)
        }
    }

    @MainActor func testRemoteWindowWithoutCatalogueRowUsesItsOwnWindowGeometryAndRejectsOwnerConflicts() throws {
        let host = WindowGeometry.WindowMapping(
            id: 11, pid: 101, frame: CGRect(x: -400, y: 80, width: 300, height: 200),
            title: nil, width: 600, height: 400)
        let leaf = AXUIElementCreateApplication(1)
        let serviceWindow = AXUIElementCreateApplication(2)
        var frame = CGRect(x: -360, y: 90, width: 200, height: 120)
        let point = CGPoint(x: -300, y: 120)
        var query = NativePointerRecipient.Queries()
        query.webArea = { _, _, _ in nil }
        query.actualPID = { _ in 202 }
        query.belongs = { _, _, _ in true }
        query.role = { CFEqual($0, serviceWindow) ? kAXWindowRole : kAXRowRole }
        query.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
        query.windowID = { _ in 22 }
        query.serviceReads = serviceReads(linked: { serviceWindow }, frame: { CFEqual($0, serviceWindow) ? frame : nil })
        query.mapping = { _ in nil }
        let recipient = try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: leaf, at: point, using: query, singleLeftClick: true)
        XCTAssertEqual(recipient.eventWindow.frame, frame)
        query.catalogue = { _ in .absent }
        XCTAssertTrue(recipient.canRelease(using: query), "A live AX-only service window is absent from public catalogues")
        query.mapping = { .init(id: $0, pid: 202, frame: frame) }
        let initiallyPublic = try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: leaf, at: point, using: query, singleLeftClick: true)
        query.catalogue = { _ in .absent }
        var publicAtPress: Bool?
        _ = try initiallyPublic.validate(host: host, pressPoint: point, using: query, onServiceWindow: { publicAtPress = $0 })
        XCTAssertEqual(publicAtPress, false)
        XCTAssertTrue(initiallyPublic.canRelease(using: query, publiclyListed: publicAtPress),
                      "A newer successful AX-only press supersedes the earlier public address evidence")
        frame.origin.y += 10
        XCTAssertEqual(try recipient.validate(host: host, using: query).frame, frame)
        query.mapping = { .init(id: $0, pid: 202, frame: frame.offsetBy(dx: 400, dy: 0)) }
        XCTAssertThrowsError(try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: leaf, at: point, using: query, singleLeftClick: true),
            "A live service process does not own a business press outside its current event window")
        XCTAssertThrowsError(try recipient.validate(host: host, pressPoint: point, using: query))
        XCTAssertTrue(recipient.canRelease(using: query), "moving after down must still allow the original release")
        query.mapping = { .init(id: $0, pid: 202, frame: frame) }
        XCTAssertEqual(try recipient.validate(host: host, pressPoint: point, using: query).frame, frame)
        query.mapping = { .init(id: $0, pid: 999, frame: frame) }
        XCTAssertThrowsError(try recipient.validate(host: host, using: query))
        XCTAssertFalse(recipient.canRelease(using: query))
        query.mapping = { _ in nil }
        query.windowID = { CFEqual($0, serviceWindow) ? 33 : 22 }
        XCTAssertThrowsError(try recipient.validate(host: host, using: query))
        query.serviceReads = serviceReads(linked: { nil }, frame: { _ in nil })
        XCTAssertThrowsError(try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: leaf, at: point, using: query, singleLeftClick: true))
    }

    @MainActor func testTranslatedImageClickKeepsItsOriginalLocalControlOrForwardingWindow() throws {
        let bounds = CGRect(x: 0, y: 0, width: 220, height: 110)
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: bounds, title: nil, width: 220, height: 110)
        let moved = WindowGeometry.WindowMapping(id: host.id, pid: host.pid, frame: bounds.offsetBy(dx: 96, dy: 0),
            title: nil, width: host.width, height: host.height)
        let window = AXUIElementCreateApplication(host.pid), local = AXUIElementCreateApplication(102)
        let web = AXUIElementCreateApplication(303), service = AXUIElementCreateApplication(202)
        let point = CGPoint(x: 42, y: 35), translated = CGPoint(x: 138, y: 35)
        var hit: AXUIElement? = local, belongs = true
        var q = NativePointerRecipient.Queries()
        q.hit = { _, _ in hit }
        q.actualPID = { CFEqual($0, service) ? 202 : CFEqual($0, web) ? 303 : host.pid }
        q.role = { _ in kAXButtonRole }
        q.belongs = { node, _, _ in !CFEqual(node, local) || belongs }
        q.webArea = { node, _, _ in CFEqual(node, web) ? web : nil }
        q.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        q.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
        q.windowID = { CFEqual($0, service) ? 22 : 11 }
        q.mapping = { .init(id: $0, pid: 202, frame: moved.frame) }
        q.serviceReads = { deadline in
            var reads = NativeHostedPointerContent.Reads(deadline: deadline)
            reads.timeout = { _, _ in .success }
            return reads
        }
        func initial() throws -> NativePointerRecipient {
            try .resolve(host, nativeWindow: window, element: nil, at: point, using: q, singleLeftClick: true)
        }
        func recheck(_ prior: NativePointerRecipient) throws -> CGWindowID {
            let refreshed = try prior.recheckCapturedPosition(host: moved, nativeWindow: window,
                point: translated, kind: .click, windowHit: { XCTFail(); return .init(windowServer: .noWindow, accessibility: nil) },
                using: q, singleLeftClick: true)
            return try refreshed.validate(host: moved, pressPoint: translated, using: q).id
        }
        let button = try initial()
        XCTAssertEqual(try recheck(button), host.id)
        hit = web
        let forwarded = try initial()
        hit = nil
        let coarse = try initial()
        hit = service
        for prior in [button, forwarded] {
            XCTAssertThrowsError(try recheck(prior)) { XCTAssertEqual(($0 as? ClassifiedFailure)?.code, .inputUnavailable) }
        }
        XCTAssertEqual(try recheck(coarse), 22, "An initially missing hit still permits a more precise hosted endpoint")
        belongs = false
        XCTAssertEqual(try recheck(button), 22, "A sibling window's unrelated hit cannot lock this host's receiver")
    }

    @MainActor func testCoarseWindowHitRefinesOnlyInsideOriginalHostForSingleLeftClick() throws {
        let host = WindowGeometry.WindowMapping(
            id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 300, height: 200),
            title: nil, width: 300, height: 200)
        let window = AXUIElementCreateApplication(101), group = AXUIElementCreateApplication(102)
        let row = AXUIElementCreateApplication(202), sibling = AXUIElementCreateApplication(303)
        let point = CGPoint(x: 60, y: 20)
        var query = NativePointerRecipient.Queries()
        query.hit = { _, _ in group }
        query.actualPID = { CFEqual($0, row) ? 202 : host.pid }
        query.role = { CFEqual($0, group) ? kAXGroupRole : kAXRowRole }
        query.belongs = { element, _, _ in !CFEqual(element, sibling) }
        query.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        query.webArea = { _, _, _ in nil }
        query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
        query.windowID = { _ in 22 }
        query.mapping = { .init(id: $0, pid: 202, frame: host.frame) }
        var searches = 0
        func resolve(_ contents: [AXUIElement], singleLeftClick: Bool = true) throws -> NativePointerRecipient {
            var sample = query
            sample.hostedContent = { root, location, pid, _ in
                searches += 1
                XCTAssertTrue(CFEqual(root, group))
                XCTAssertEqual(location, point)
                XCTAssertEqual(pid, host.pid)
                return contents.map { .init($0) }
            }
            return try NativePointerRecipient.resolve(host, nativeWindow: window, element: nil, at: point,
                                                      using: sample, singleLeftClick: singleLeftClick)
        }
        let initial = try resolve([row])
        XCTAssertTrue(initial.isRemote)
        var changed = query
        let replacement = AXUIElementCreateApplication(204)
        changed.hostedContent = { _, _, _, _ in [.init(replacement)] }
        changed.actualPID = { CFEqual($0, replacement) ? 204 : host.pid }
        changed.endpoint = { .init(element: $0, pid: 204, kind: .prohibitedApplication) }
        changed.windowID = { _ in 24 }
        changed.mapping = { .init(id: $0, pid: 204, frame: host.frame) }
        XCTAssertThrowsError(try initial.recheckCapturedPosition(
            host: host, nativeWindow: window, point: point, kind: .click,
            windowHit: { .init(windowServer: .noWindow, accessibility: nil) }, using: changed, singleLeftClick: true))
        XCTAssertThrowsError(try resolve([row, group]))
        XCTAssertEqual(try resolve([]).eventWindow.id, 11)
        let otherClick = try resolve([], singleLeftClick: false)
        XCTAssertEqual(otherClick.eventWindow.id, 11)
        query.hostedContent = { _, _, _, _ in
            XCTFail("Hover cannot qualify a right or multiple click for the single-left-click receiver search")
            return []
        }
        _ = try otherClick.recheckCapturedPosition(host: host, nativeWindow: window, point: point, kind: .click,
                                                    windowHit: { .init(windowServer: .noWindow, accessibility: nil) },
                                                    using: query)
        query.hit = { _, _ in sibling }
        XCTAssertEqual(try resolve([]).eventWindow.id, 11)
        XCTAssertEqual(searches, 3)
    }

    @MainActor func testBoundServiceClickWithAnOffsetUsesTheOriginalControlAtThePoint() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: -80, y: 40, width: 300, height: 200),
                                                title: nil, width: 600, height: 400)
        let hostWindow = AXUIElementCreateApplication(101), field = AXUIElementCreateApplication(202)
        let serviceFrame = CGRect(x: -60, y: 60, width: 140, height: 100)
        let point = CGPoint(x: -5, y: 80)
        var query = NativePointerRecipient.Queries()
        query.actualPID = { CFEqual($0, hostWindow) ? host.pid : 202 }
        query.windowID = { CFEqual($0, hostWindow) ? host.id : 22 }
        query.belongs = { _, _, _ in true }
        query.serviceReads = serviceReads(linked: { nil }, frame: { _ in nil })
        query.webArea = { _, _, _ in nil }
        query.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
        let other = AXUIElementCreateApplication(203), hostingView = AXUIElementCreateApplication(204)
        query.actualPID = { CFEqual($0, field) ? 202 : host.pid }
        query.role = { CFEqual($0, hostingView) ? kAXGroupRole : kAXTextFieldRole }
        var direct: AXUIElement? = field, visible = [field], pointReads = 0, contentReads = 0
        var currentFrame = serviceFrame
        query.mapping = { .init(id: $0, pid: 202, frame: currentFrame) }
        query.serviceHit = { pid, location, _ in
            XCTAssertEqual(pid, 202)
            XCTAssertEqual(location, point)
            pointReads += 1
            return direct
        }
        query.hostedContent = { root, location, presenter, _ in
            XCTAssertTrue(CFEqual(hostWindow, root))
            XCTAssertEqual(location, point)
            XCTAssertEqual(presenter, host.pid)
            contentReads += 1
            return visible.map { .init($0) }
        }
        func select(hit: AXUIElement? = nil, foreground: Bool = false, single: Bool = true, at location: CGPoint? = nil,
                    until deadline: TimeInterval = .infinity) throws -> NativePointerRecipient.ServiceHit? {
            try NativePointerRecipient.coarseServiceHit(hit ?? hostWindow, target: field, nativeWindow: hostWindow,
                host: host, point: location ?? point, foreground: foreground, singleLeftClick: single,
                until: deadline, using: query)
        }
        for foreground in [false, true] {
            guard case .exact(let selected) = try select(foreground: foreground) else {
                return XCTFail("The original control and its service agree independently on the offset point")
            }
            XCTAssertEqual(selected.eventWindow.frame, serviceFrame)
            XCTAssertEqual(BackgroundEvents.pointerLocation(point, window: selected.eventWindow), CGPoint(x: 55, y: 20))
        }
        direct = other
        XCTAssertNil(try select())
        XCTAssertEqual(contentReads, 2, "A different control in the same service already contradicts the target")
        direct = field
        visible = [field, other]
        XCTAssertNil(try select(), "An overlay cannot inherit the retained control's hit")
        visible = []
        XCTAssertNil(try select())
        let reads = pointReads
        XCTAssertNil(try select(foreground: true, single: false))
        XCTAssertNil(try select(at: CGPoint(x: 190, y: 80)))
        XCTAssertNil(try select(until: 0))
        XCTAssertEqual(pointReads, reads)
        currentFrame = host.frame
        guard case .foregroundGeometry = try select(foreground: true, single: false) else {
            return XCTFail("Keep the existing foreground route with its original geometry and gesture scope")
        }
        XCTAssertEqual(pointReads, reads)
        XCTAssertNil(try select(single: false))
        visible = [field]
        guard case .exact = try select(hit: hostingView, foreground: true) else {
            return XCTFail("A coarse hosting group needs independent evidence from the visible content and service")
        }
        direct = other
        XCTAssertNil(try select(hit: hostingView, foreground: true), "Even matching frames cannot qualify a host group alone")
        query.actualPID = { CFEqual($0, hostWindow) || CFEqual($0, hostingView) ? host.pid : 202 }
        query.serviceReads = { limit in
            var reads = NativeHostedPointerContent.Reads(deadline: limit)
            reads.timeout = { _, _ in .success }
            reads.attribute = { node, key in
                guard key == kAXRoleAttribute else { return nil }
                return (CFEqual(node, field) ? kAXRowRole : kAXCheckBoxRole) as CFString
            }
            return reads
        }
        guard case .otherControl(let switchHit) = try select(foreground: true) else {
            return XCTFail("A real switch hit must reach selection even when both windows have identical frames")
        }
        XCTAssertTrue(CFEqual(switchHit, other))
        let center = NativeElementHitSelection.Candidate(point: point, source: .center)
        let decision = try XCTUnwrap(NativeElementHitSelection.select([center], canContinue: { _ in true }) { _ in
            .init(evidence: .result(.success, relation: .otherControl), hit: switchHit, foreground: true)
        })
        XCTAssertEqual(decision.basis, .rejected)
    }

    @MainActor func testHostedRowPreparationKeepsTheOriginalControlAcrossTheFirstPress() async throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 160, height: 100),
                                                title: nil, width: 160, height: 100)
        let window = AXUIElementCreateApplication(101), row = AXUIElementCreateApplication(202)
        let list = AXUIElementCreateApplication(203), cell = AXUIElementCreateApplication(204)
        let toggle = AXUIElementCreateApplication(205), neighbor = AXUIElementCreateApplication(206)
        let point = CGPoint(x: 80, y: 50)
        var q = NativePointerRecipient.Queries()
        q.actualPID = { CFEqual($0, window) ? 101 : 202 }
        q.windowID = { CFEqual($0, window) ? 11 : 22 }
        q.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        q.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
        q.belongs = { _, _, _ in true }
        q.webArea = { _, _, _ in nil }
        q.mapping = { .init(id: $0, pid: 202, frame: host.frame) }
        q.serviceReads = { deadline in
            var reads = NativeHostedPointerContent.Reads(deadline: deadline)
            reads.timeout = { _, _ in .success }
            reads.process = { _ in 202 }
            reads.actions = { _ in [] }
            reads.children = { _, _, _ in [] }
            reads.attribute = { node, key in
                switch key {
                case kAXRoleAttribute:
                    if CFEqual(node, list) { return kAXOutlineRole as CFString }
                    if CFEqual(node, toggle) { return kAXCheckBoxRole as CFString }
                    return (CFEqual(node, cell) ? kAXCellRole : kAXRowRole) as CFString
                case kAXSelectedAttribute: return kCFBooleanFalse
                case kAXParentAttribute: return CFEqual(node, cell) ? row : list
                default: return nil
                }
            }
            return reads
        }
        let original = try NativePointerRecipient.resolve(host, nativeWindow: window, element: row, at: point,
                                                          using: q, singleLeftClick: true)
        func qualifies(_ hit: AXUIElement?, visible: [AXUIElement], bound: AXUIElement? = nil) throws -> Bool {
            var query = q
            query.serviceHit = { _, _, _ in hit }
            query.hostedContent = { _, _, _, _ in visible.map { .init($0) } }
            return try original.confirmsSelectableServiceRow(host: host, at: point, bound: bound,
                                                              until: .infinity, using: query)
        }
        XCTAssertTrue(try qualifies(row, visible: [row], bound: row))
        XCTAssertTrue(try qualifies(cell, visible: [row]))
        XCTAssertFalse(try qualifies(toggle, visible: [row]))
        XCTAssertFalse(try qualifies(cell, visible: [row], bound: toggle))
        XCTAssertFalse(try qualifies(neighbor, visible: [neighbor]))
        XCTAssertFalse(try qualifies(cell, visible: [neighbor]))
        XCTAssertFalse(try qualifies(cell, visible: [row, neighbor]))
        XCTAssertFalse(try qualifies(nil, visible: [row]))

        var queried = q
        queried.hit = { _, _ in row }
        queried.serviceHit = { _, _, _ in cell }
        queried.hostedContent = { _, _, _, _ in [.init(row)] }
        let captured = try XCTUnwrap(NativePointerRecipient.selectableServiceRow(
            hit: row, hitRole: kAXRowRole, bound: nil, retained: nil, root: window, host: host, at: point, using: queried))
        XCTAssertTrue(original.matchesService(captured))
        XCTAssertNil(try NativePointerRecipient.selectableServiceRow(
            hit: row, hitRole: kAXRowRole, bound: toggle, retained: original, root: window, host: host, at: point, using: queried))
        let finer = try NativePointerRecipient.resolve(host, nativeWindow: window, element: cell, at: point,
                                                        using: queried, singleLeftClick: true)
        XCTAssertNoThrow(try finer.recheckPreparedServiceRow(original, host: host, at: point, using: queried))
        var selectionUnknown = queried
        let serviceReads = queried.serviceReads
        selectionUnknown.serviceReads = { deadline in
            var reads = serviceReads(deadline)
            let attribute = reads.attribute
            reads.attribute = { node, key in key == kAXSelectedAttribute ? nil : attribute(node, key) }
            return reads
        }
        XCTAssertNil(try NativePointerRecipient.selectableServiceRow(
            hit: row, hitRole: kAXRowRole, bound: row, retained: original, root: window, host: host, at: point, using: selectionUnknown))
        XCTAssertNoThrow(try finer.recheckPreparedServiceRow(original, host: host, at: point, using: selectionUnknown))
        queried.hit = { _, _ in XCTFail("an ordinary control should not require service resolution"); return nil }
        XCTAssertNil(try NativePointerRecipient.selectableServiceRow(
            hit: toggle, hitRole: kAXCheckBoxRole, bound: nil, retained: nil, root: window, host: host, at: point, using: queried))

        let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "click",
            parameters: ["x": point.x, "y": point.y], foreground: false)
        let gesture = try NativePointerEvents(request: intent, from: point, to: nil, viewport: host.frame.size,
                                              source: Input.source(), windowID: 22, positionBeforeGesture: false)
        for covered in [true, false] {
            var query = q
            query.hostedContent = { _, _, _, _ in [.init(row)] }
            query.serviceHit = { _, _, _ in covered ? toggle : cell }
            var posted = [CGEventType](), firstPressChecks = 0
            do {
                try await gesture.deliver(check: { _, _ in }, post: { event, _ in posted.append(event.type) },
                    canRelease: { true }, skipped: { XCTFail("unexpected missing release") },
                    onDispatch: {}, onPosted: {}, beforeFirstInput: { location, _ in
                        firstPressChecks += 1
                        try original.recheckPreparedServiceRow(original, host: host, at: location, using: query)
                    }, sleep: { _ in })
                XCTAssertFalse(covered)
            } catch let error as DriverError {
                XCTAssertTrue(covered)
                XCTAssertEqual(error.code, .inputUnavailable)
            }
            XCTAssertEqual(firstPressChecks, 1)
            XCTAssertEqual(posted, covered ? [] : [.leftMouseDown, .leftMouseUp])
        }
    }

    @MainActor func testBoundServiceSingleClickKeepsAnIndependentControlHitAheadOfWindowGeometry() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 300, height: 200),
                                                title: nil, width: 300, height: 200)
        let window = AXUIElementCreateApplication(101), target = AXUIElementCreateApplication(202)
        let hit = AXUIElementCreateApplication(203), container = AXUIElementCreateApplication(204)
        func result(targetRole: String = kAXTextFieldRole, hitRole: String = kAXTextFieldRole,
                    hitParent: CFTypeRef?, hitPID: pid_t? = 202, hitWindow: CGWindowID? = 22,
                    single: Bool = true) throws -> NativePointerRecipient.ServiceHit? {
            var query = NativePointerRecipient.Queries()
            query.actualPID = { CFEqual($0, window) ? host.pid : CFEqual($0, hit) ? hitPID : 202 }
            query.windowID = { CFEqual($0, window) ? host.id : CFEqual($0, hit) ? hitWindow : 22 }
            query.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
            query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
            query.belongs = { _, _, _ in true }
            query.webArea = { _, _, _ in nil }
            query.mapping = { .init(id: $0, pid: 202, frame: host.frame) }
            query.serviceHit = { _, _, _ in
                XCTAssertTrue(single, "Only a single left click performs the point read")
                return hit
            }
            query.serviceReads = { deadline in
                var reads = NativeHostedPointerContent.Reads(deadline: deadline)
                reads.timeout = { _, _ in .success }
                reads.attribute = { node, key in
                    switch key {
                    case kAXRoleAttribute: return (CFEqual(node, target) ? targetRole : hitRole) as CFString
                    case kAXParentAttribute: return CFEqual(node, target) ? container : hitParent
                    default: return nil
                    }
                }
                return reads
            }
            return try NativePointerRecipient.coarseServiceHit(window, target: target, nativeWindow: window, host: host,
                point: CGPoint(x: 50, y: 50), foreground: true, singleLeftClick: single, until: .infinity, using: query)
        }
        for roles in [(kAXTextFieldRole, kAXTextFieldRole), (kAXTextFieldRole, kAXButtonRole),
                      (kAXButtonRole, kAXCheckBoxRole), (kAXRowRole, kAXRowRole), (kAXRowRole, kAXSliderRole),
                      (kAXTextAreaRole, kAXButtonRole), (kAXTextFieldRole, kAXTextAreaRole),
                      (kAXComboBoxRole, kAXButtonRole)] {
            let parent = roles.1 == kAXSliderRole ? target : container
            let selected = try result(targetRole: roles.0, hitRole: roles.1, hitParent: parent)
            if case .otherControl(let conflicting) = selected { XCTAssertTrue(CFEqual(conflicting, hit)) }
            else { XCTFail("A second control must exclude this point: \(roles)") }
        }
        for parent: CFTypeRef? in [target, nil, "malformed" as CFString] {
            guard case .foregroundGeometry = try result(hitParent: parent) else { return XCTFail("No peer relationship") }
        }
        guard case .foregroundGeometry = try result(hitRole: kAXTextAreaRole, hitParent: target) else {
            return XCTFail("An internal editor belongs to its field")
        }
        guard case .foregroundGeometry = try result(targetRole: kAXComboBoxRole, hitRole: kAXButtonRole, hitParent: target),
              case .foregroundGeometry = try result(targetRole: kAXTextAreaRole, hitRole: kAXStaticTextRole, hitParent: container)
        else { return XCTFail("An owned button or passive caption is not an independent control") }
        for address: (pid_t?, CGWindowID?) in [(999, 22), (nil, 22), (202, 33), (202, nil)] {
            for role in [kAXTextFieldRole, kAXButtonRole] {
                guard case .foregroundGeometry = try result(hitRole: role, hitParent: container,
                                                            hitPID: address.0, hitWindow: address.1)
                else { return XCTFail("Only the bound service window proves a conflict") }
            }
        }
        guard case .foregroundGeometry = try result(hitParent: container, single: false) else {
            return XCTFail("Preserve other gestures")
        }
    }

    @MainActor func testSameRemoteClickCanRefreshGeometryFromEitherLiveSource() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 300, height: 200),
                                                title: nil, width: 600, height: 400)
        let point = CGPoint(x: 64, y: 70), leaf = AXUIElementCreateApplication(1)
        let window = AXUIElementCreateApplication(2), hostWindow = AXUIElementCreateApplication(3)
        var serviceFrame = CGRect(x: 30, y: 40, width: 90, height: 60)
        var linked = true, geometryReads = 0, declarations = 0
        var serviceDeclaresWindow = false
        var query = NativePointerRecipient.Queries()
        query.actualPID = { CFEqual($0, hostWindow) ? host.pid : 202 }
        query.belongs = { _, _, _ in true }
        query.role = { CFEqual($0, leaf) ? kAXTextFieldRole : kAXWindowRole }
        query.hit = { _, _ in hostWindow }
        query.hostedContent = { root, at, owner, _ in
            XCTAssertTrue(CFEqual(root, hostWindow))
            XCTAssertEqual(at, point)
            XCTAssertEqual(owner, host.pid)
            return [.init(leaf)]
        }
        query.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        query.webArea = { _, _, _ in nil }
        query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
        query.windowID = { CFEqual($0, hostWindow) ? host.id : 22 }
        query.serviceReads = serviceReads(linked: { linked ? window : hostWindow }, declared: {
            declarations += 1
            return serviceDeclaresWindow ? [hostWindow, window] : []
        }, frame: {
            geometryReads += 1
            XCTAssertTrue(CFEqual($0, window))
            return serviceFrame
        })
        query.mapping = { .init(id: $0, pid: 202, frame: serviceFrame) }
        func click() throws -> NativePointerRecipient {
            try NativePointerRecipient.resolve(host, nativeWindow: hostWindow, element: nil, at: point,
                                               using: query, singleLeftClick: true)
        }
        let fromCatalogue = try click()
        XCTAssertEqual(fromCatalogue.eventWindow.id, 22)
        XCTAssertEqual(fromCatalogue.eventWindow.pid, 202)
        XCTAssertEqual(geometryReads, 0)
        query.mapping = { _ in nil }
        serviceFrame.origin.x += 8
        XCTAssertEqual(try fromCatalogue.validate(host: host, pressPoint: point, using: query).frame, serviceFrame)
        let fromAX = try click()
        query.mapping = { .init(id: $0, pid: 202, frame: serviceFrame) }
        linked = false
        XCTAssertEqual(try fromAX.validate(host: host, pressPoint: point, using: query).frame, serviceFrame)
        XCTAssertEqual(declarations, 0)
        query.mapping = { _ in nil }
        XCTAssertThrowsError(try click(), "The presenting document cannot supply service geometry")
        serviceDeclaresWindow = true
        let declared = try click()
        XCTAssertEqual(try declared.validate(host: host, pressPoint: point, using: query).frame, serviceFrame)
        query.mapping = { id in .init(id: id, pid: 202, frame: nil) }
        XCTAssertEqual(try fromCatalogue.validate(host: host, pressPoint: point, using: query).frame, serviceFrame)
        let conflictingRow: [String: Any] = [kCGWindowNumber as String: 22, kCGWindowOwnerPID as String: 303]
        XCTAssertNil(NativeInputWindowQuery.row(conflictingRow), "There is no usable geometry in this record")
        query.mapping = { _ in NativeInputWindowQuery.catalogueWindow(conflictingRow) }
        let declarationsBeforeConflict = declarations
        XCTAssertThrowsError(try click())
        XCTAssertThrowsError(try declared.validate(host: host, pressPoint: point, using: query))
        XCTAssertFalse(declared.canRelease(using: query))
        XCTAssertEqual(declarations, declarationsBeforeConflict)
        query.mapping = { _ in nil }
        serviceDeclaresWindow = false
        let reads = geometryReads
        let lists = declarations
        XCTAssertTrue(fromAX.canRelease(using: query))
        XCTAssertEqual(geometryReads, reads)
        XCTAssertEqual(declarations, lists)
        query.windowID = { _ in host.id }
        XCTAssertThrowsError(try click(), "A service cannot claim the known presenter's CG window as its own")
        XCTAssertEqual(declarations, lists)
    }

    @MainActor func testCapturedDragRequalifiesAnIncompatibleEndpointInTheOriginalForegroundWindow() async throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101,
            frame: CGRect(x: 40, y: 30, width: 400, height: 300), title: nil, width: 400, height: 300)
        let start = CGPoint(x: 140, y: 160)
        let backgroundLeaf = AXUIElementCreateApplication(201)
        let foregroundLeaf = AXUIElementCreateApplication(202)
        var prepares = 0
        var query = NativePointerRecipient.Queries()
        query.hit = { _, _ in backgroundLeaf }
        query.actualPID = { CFEqual($0, backgroundLeaf) ? 201 : 202 }
        query.belongs = { _, _, window in window.id == host.id }
        query.process = { .init(pid: $0, parent: 101, seconds: 1, microseconds: 0, executable: "/test") }
        query.windowID = { _ in 22 }
        query.mapping = { .init(id: $0, pid: 202, frame: host.frame) }
        query.endpoint = {
            CFEqual($0, backgroundLeaf)
                ? .init(element: $0, pid: 201, kind: .ordinaryApplication)
                : .init(element: $0, pid: 202, kind: .prohibitedApplication)
        }
        query.webArea = { _, _, _ in nil }
        let exactHit = NativeInputWindowHit(
            windowServer: .window(host.id), accessibility: nil, accessibilityElement: foregroundLeaf)
        let siblingHit = NativeInputWindowHit(
            windowServer: .window(host.id + 1), accessibility: nil, accessibilityElement: foregroundLeaf)
        let resolved = try await NativePointerRecipient.resolveCapturedDrag(
            host, nativeWindow: nil, at: start, foregroundHit: nil, using: query, sampleForeground: {
                prepares += 1
                return (host, start, exactHit)
            })
        XCTAssertTrue(resolved.foregroundRecovered)
        XCTAssertEqual(prepares, 1)
        XCTAssertEqual(resolved.recipient.eventWindow.id, 22)
        XCTAssertEqual(resolved.recipient.eventWindow.pid, 202)
        XCTAssertEqual(try resolved.recipient.recheckCapturedForegroundDrag(
            host, nativeWindow: nil, at: start, hit: exactHit, using: query).eventWindow.id, 22)
        XCTAssertThrowsError(try resolved.recipient.recheckCapturedForegroundDrag(
            host, nativeWindow: nil, at: start, hit: siblingHit, using: query))

        let direct = try await NativePointerRecipient.resolveCapturedDrag(
            host, nativeWindow: nil, at: start, foregroundHit: exactHit, using: query, sampleForeground: {
                XCTFail("An available direct recipient must not trigger activation")
                return (host, start, exactHit)
            })
        XCTAssertFalse(direct.foregroundRecovered)

        let endpoint = query.endpoint
        query.endpoint = { CFEqual($0, backgroundLeaf) ? nil : try endpoint($0) }
        do {
            _ = try await NativePointerRecipient.resolveCapturedDrag(
                host, nativeWindow: nil, at: start, foregroundHit: nil, using: query, sampleForeground: {
                    XCTFail("A missing AX endpoint must not trigger activation")
                    return (host, start, exactHit)
                })
            XCTFail("An unknown foreign endpoint must not dispatch")
        } catch {}

        query.endpoint = endpoint
        let translated = WindowGeometry.WindowMapping(
            id: host.id, pid: host.pid, frame: host.frame.offsetBy(dx: 240, dy: 180),
            title: nil, width: host.width, height: host.height)
        let plan = try NativeCapturedPointerPlan.resolve(original: host, current: translated)
        let startPixel = CGPoint(x: 100, y: 130)
        let endPixel = CGPoint(x: 120, y: 145)
        var foregroundPoint: CGPoint?
        query.systemHit = { point in
            foregroundPoint = point
            return foregroundLeaf
        }
        let windowHit = NativeInputWindowHit(windowServer: .window(host.id), accessibility: nil)
        let moved = try await NativePointerRecipient.resolveCapturedDrag(
            host, nativeWindow: nil, at: start, foregroundHit: nil, using: query, sampleForeground: {
                (plan.mapping, try plan.point(startPixel), windowHit)
            })
        XCTAssertTrue(moved.foregroundRecovered)
        XCTAssertEqual(foregroundPoint, CGPoint(x: 380, y: 340))
        XCTAssertEqual(try plan.point(endPixel), CGPoint(x: 400, y: 355))
        XCTAssertNoThrow(try plan.requireCurrent(translated))
        XCTAssertThrowsError(try plan.requireCurrent(host))
        XCTAssertNoThrow(try plan.requireCurrent(host, continuingDrag: true))
    }

    @MainActor func testCapturedDragRecoveryCanSelectTheExactForegroundHostAndKeepItBeforeInput() async throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101,
            frame: CGRect(x: 40, y: 30, width: 400, height: 300), title: nil, width: 400, height: 300)
        let start = CGPoint(x: 140, y: 160)
        let backgroundLeaf = AXUIElementCreateApplication(201)
        let hostLeaf = AXUIElementCreateApplication(101)
        let remoteLeaf = AXUIElementCreateApplication(202)
        var query = NativePointerRecipient.Queries()
        query.hit = { _, _ in backgroundLeaf }
        query.actualPID = {
            if CFEqual($0, hostLeaf) { return 101 }
            return CFEqual($0, backgroundLeaf) ? 201 : 202
        }
        query.belongs = { _, _, window in window.id == host.id }
        query.process = {
            .init(pid: $0, parent: 101, seconds: 1, microseconds: 0, executable: "/test")
        }
        query.windowID = { _ in 22 }
        query.mapping = { .init(id: $0, pid: 202, frame: host.frame) }
        query.endpoint = {
            CFEqual($0, backgroundLeaf)
                ? .init(element: $0, pid: 201, kind: .ordinaryApplication)
                : .init(element: $0, pid: 202, kind: .prohibitedApplication)
        }
        query.webArea = { _, _, _ in nil }
        let exactHit = NativeInputWindowHit(
            windowServer: .window(host.id), accessibility: nil, accessibilityElement: hostLeaf)
        let remoteHit = NativeInputWindowHit(
            windowServer: .window(host.id), accessibility: nil, accessibilityElement: remoteLeaf)
        let wrongWindow = NativeInputWindowHit(
            windowServer: .window(host.id + 1), accessibility: nil, accessibilityElement: hostLeaf)

        let resolved = try await NativePointerRecipient.resolveCapturedDrag(
            host, nativeWindow: nil, at: start, foregroundHit: nil, using: query,
            sampleForeground: { (host, start, exactHit) })
        XCTAssertTrue(resolved.foregroundRecovered)
        XCTAssertFalse(resolved.recipient.isRemote)
        XCTAssertEqual(resolved.recipient.eventWindow.id, host.id)
        XCTAssertEqual(resolved.recipient.eventWindow.pid, host.pid)
        XCTAssertEqual(try resolved.recipient.recheckCapturedForegroundDrag(
            host, nativeWindow: nil, at: start, hit: exactHit, using: query).eventWindow.id, host.id)
        XCTAssertThrowsError(try resolved.recipient.recheckCapturedForegroundDrag(
            host, nativeWindow: nil, at: start, hit: wrongWindow, using: query))
        XCTAssertThrowsError(try resolved.recipient.recheckCapturedForegroundDrag(
            host, nativeWindow: nil, at: start, hit: remoteHit, using: query))
        var hostedQuery = query
        hostedQuery.webArea = { _, _, pid in pid == 202 ? remoteLeaf : nil }
        hostedQuery.windowID = { CFEqual($0, remoteLeaf) ? host.id : 22 }
        let hosted = try await NativePointerRecipient.resolveCapturedDrag(
            host, nativeWindow: nil, at: start, foregroundHit: nil, using: hostedQuery,
            sampleForeground: { (host, start, remoteHit) })
        XCTAssertTrue(hosted.foregroundRecovered)
        XCTAssertFalse(hosted.recipient.isRemote)
        XCTAssertEqual(hosted.recipient.eventWindow.id, host.id)
        XCTAssertEqual(try hosted.recipient.recheckCapturedForegroundDrag(
            host, nativeWindow: nil, at: start, hit: remoteHit, using: hostedQuery).eventWindow.id, host.id)
        XCTAssertThrowsError(try hosted.recipient.recheckCapturedForegroundDrag(
            host, nativeWindow: nil, at: start, hit: remoteHit, using: query))

        let physicalHit = NativeInputWindowHit(windowServer: .window(host.id), accessibility: nil)
        var foregroundQuery = query
        foregroundQuery.systemHit = { _ in hostLeaf }
        let alreadyForeground = try await NativePointerRecipient.resolveCapturedDrag(
            host, nativeWindow: nil, at: start, foregroundHit: physicalHit, using: foregroundQuery)
        XCTAssertTrue(alreadyForeground.foregroundRecovered)
        XCTAssertEqual(alreadyForeground.recipient.eventWindow.id, host.id)
        let drag = try NativePointerIntent(unit: "pointer_sequence", kind: "drag",
            parameters: ["fromX": start.x, "fromY": start.y, "toX": 180, "toY": 160], foreground: false)
        let end = CGPoint(x: 180, y: 160)
        let sequence = try NativePointerEvents(
            request: drag, from: start, to: end, viewport: host.frame.size,
            source: Input.source(), windowID: alreadyForeground.recipient.eventWindow.id, positionBeforeGesture: true)
        for hit in [physicalHit, wrongWindow] {
            var posted = [CGEventType]()
            var rechecks = 0
            do {
                try await sequence.deliver(
                    check: { _, _ in }, post: { event, _ in posted.append(event.type) },
                    canRelease: { true }, skipped: { XCTFail("An accepted drag must release") },
                    onDispatch: {}, onPosted: {}, beforeFirstInput: { point, positioned in
                        guard positioned else { return }
                        rechecks += 1
                        let current = try alreadyForeground.recipient.recheckCapturedForegroundDrag(
                            host, nativeWindow: nil, at: point, hit: hit, using: foregroundQuery)
                        XCTAssertEqual(current.eventWindow.id, host.id)
                    })
                XCTAssertEqual(hit, physicalHit)
            } catch let error as DriverError {
                XCTAssertEqual(hit, wrongWindow)
                XCTAssertEqual(error.code, .inputUnavailable)
            }
            XCTAssertEqual(rechecks, 1)
            XCTAssertEqual(posted.filter { $0 == .leftMouseDown || $0 == .leftMouseUp },
                           hit == physicalHit ? [.leftMouseDown, .leftMouseUp] : [])
        }

        foregroundQuery.hit = { _, _ in hostLeaf }
        let directLocal = try await NativePointerRecipient.resolveCapturedDrag(
            host, nativeWindow: nil, at: start, foregroundHit: physicalHit, using: foregroundQuery)
        XCTAssertFalse(directLocal.foregroundRecovered)
        XCTAssertEqual(directLocal.recipient.eventWindow.id, host.id)
        foregroundQuery.hit = { _, _ in nil }
        foregroundQuery.systemHit = { _ in nil }
        let unknownContent = try await NativePointerRecipient.resolveCapturedDrag(
            host, nativeWindow: nil, at: start, foregroundHit: physicalHit, using: foregroundQuery)
        XCTAssertFalse(unknownContent.foregroundRecovered)
        XCTAssertEqual(unknownContent.recipient.eventWindow.id, host.id)
        foregroundQuery.hit = query.hit
        do {
            _ = try await NativePointerRecipient.resolveCapturedDrag(
                host, nativeWindow: nil, at: start, foregroundHit: physicalHit, using: foregroundQuery)
            XCTFail("An exact window alone does not prove an alternate content receiver")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .inputUnavailable)
        }

        let previousProcess = query.process
        query.process = {
            if $0 == host.pid {
                return .init(pid: $0, parent: 101, seconds: 2, microseconds: 0, executable: "/test")
            }
            return previousProcess($0)
        }
        XCTAssertThrowsError(try resolved.recipient.recheckCapturedForegroundDrag(
            host, nativeWindow: nil, at: start, hit: exactHit, using: query))
    }

    @MainActor func testCapturedDragClassifiesAnIncompatibleEndpointFirstLocatedAfterPositioning() async throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101,
            frame: CGRect(x: 40, y: 30, width: 400, height: 300), title: nil, width: 400, height: 300)
        let start = CGPoint(x: 140, y: 160)
        let end = CGPoint(x: 180, y: 190)
        let foreignLeaf = AXUIElementCreateApplication(201)
        let foregroundLeaf = AXUIElementCreateApplication(host.pid)
        var query = NativePointerRecipient.Queries()
        var posted = [CGEventType]()
        var dispatches = 0
        query.hit = { _, _ in foreignLeaf }
        query.actualPID = { CFEqual($0, foregroundLeaf) ? host.pid : 201 }
        query.belongs = { _, _, window in window.id == host.id && posted.contains(.mouseMoved) }
        query.documentWindow = { _, _ in nil }
        query.webArea = { _, _, _ in nil }
        query.process = { .init(pid: $0, parent: host.pid, seconds: 1, microseconds: 0, executable: "/test") }
        query.endpoint = { .init(element: $0, pid: 201, kind: .ordinaryApplication) }

        let initial = try await NativePointerRecipient.resolveCapturedDrag(
            host, nativeWindow: nil, at: start, foregroundHit: nil, using: query, sampleForeground: {
                XCTFail("An unlocated hit before positioning gives no reason to activate")
                throw DriverError("unexpected activation", code: .inputUnavailable)
            })
        XCTAssertFalse(initial.foregroundRecovered)
        XCTAssertEqual(initial.recipient.eventWindow.id, host.id)
        let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "drag",
            parameters: ["fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y], foreground: false)
        let sequence = try NativePointerEvents(
            request: intent, from: start, to: end, viewport: host.frame.size,
            source: Input.source(), windowID: host.id)
        do {
            try await sequence.deliver(
                check: { _, _ in }, post: { event, _ in posted.append(event.type) },
                canRelease: { true }, skipped: { XCTFail("No release is owed before the press") },
                onDispatch: { dispatches += 1 }, onPosted: {},
                beforeFirstInput: { point, positioned in
                    guard positioned else { return }
                    _ = try initial.recipient.recheckCapturedPosition(
                        host: host, nativeWindow: nil, point: point, kind: .drag,
                        windowHit: { .init(windowServer: .noWindow, accessibility: nil) }, using: query,
                        allowForegroundDragRecovery: true)
                })
            XCTFail("An incompatible background endpoint cannot receive the original press")
        } catch {
            XCTAssertTrue(error is NativePointerRecipient.IncompatibleBackgroundDragEndpoint, "\(error)")
        }
        XCTAssertEqual(posted, [.mouseMoved])
        XCTAssertEqual(dispatches, 0)

        let ordinaryEndpoint = query.endpoint
        query.endpoint = { _ in nil }
        XCTAssertThrowsError(try initial.recipient.recheckCapturedPosition(
            host: host, nativeWindow: nil, point: start, kind: .drag,
            windowHit: { .init(windowServer: .noWindow, accessibility: nil) }, using: query,
            allowForegroundDragRecovery: true)) { error in
                XCTAssertFalse(error is NativePointerRecipient.IncompatibleBackgroundDragEndpoint)
            }

        query.endpoint = ordinaryEndpoint
        XCTAssertThrowsError(try initial.recipient.recheckCapturedPosition(
            host: host, nativeWindow: nil, point: start, kind: .drag,
            windowHit: { .init(windowServer: .noWindow, accessibility: nil) }, using: query)) { error in
                XCTAssertFalse(error is NativePointerRecipient.IncompatibleBackgroundDragEndpoint)
            }

        posted.removeAll()
        let translated = WindowGeometry.WindowMapping(
            id: host.id, pid: host.pid, frame: host.frame.offsetBy(dx: 25, dy: 15),
            title: nil, width: host.width, height: host.height)
        let image = try NativeCapturedPointerPlan.resolve(original: host, current: translated)
        let movedStart = try image.point(CGPoint(x: start.x - host.frame.minX, y: start.y - host.frame.minY))
        let movedEnd = try image.point(CGPoint(x: end.x - host.frame.minX, y: end.y - host.frame.minY))
        let foregroundHit = NativeInputWindowHit(
            windowServer: .window(host.id), accessibility: nil, accessibilityElement: foregroundLeaf)
        var preparations = 0
        var pressed = [CGPoint]()
        var released = [CGPoint]()
        try await NativePointerRecipient.deliverWithCapturedDragRecovery(
            nativeWindow: nil, using: query, sampleForeground: {
                XCTAssertEqual(posted, [.mouseMoved])
                XCTAssertEqual(dispatches, 0)
                preparations += 1
                return (translated, movedStart, foregroundHit)
            }
        ) { recovered in
            let active: NativePointerEvents
            if let recovered {
                XCTAssertEqual(recovered.eventWindow.id, host.id)
                XCTAssertEqual(recovered.eventWindow.pid, host.pid)
                active = try NativePointerEvents(
                    request: intent, from: movedStart, to: movedEnd, viewport: translated.frame.size,
                    source: Input.source(), windowID: recovered.eventWindow.id)
            } else { active = sequence }
            try await active.deliver(
                check: { _, held in
                    if let recovered, !held {
                        _ = try recovered.recheckCapturedForegroundDrag(
                            translated, nativeWindow: nil, at: movedStart, hit: foregroundHit, using: query)
                    }
                }, post: { event, point in
                    posted.append(event.type)
                    if event.type == .leftMouseDown { pressed.append(point) }
                    if event.type == .leftMouseUp { released.append(point) }
                }, canRelease: { true }, skipped: { XCTFail("The original drag owes a release") },
                onDispatch: { dispatches += 1 }, onPosted: {}, beforeFirstInput: { point, positioned in
                    guard positioned else { return }
                    if recovered == nil {
                        _ = try initial.recipient.recheckCapturedPosition(
                            host: host, nativeWindow: nil, point: point, kind: .drag,
                            windowHit: { .init(windowServer: .noWindow, accessibility: nil) }, using: query,
                            allowForegroundDragRecovery: true)
                    }
                })
        }
        XCTAssertEqual(preparations, 1)
        XCTAssertEqual(posted.filter { $0 == .mouseMoved }.count, 2)
        XCTAssertEqual(pressed, [movedStart])
        XCTAssertEqual(released, [movedEnd])
    }

    @MainActor func testLateCapturedDragRecoveryRequiresItsOwnTrackingExit() async throws {
        enum TrackingExit: CaseIterable { case none, submitted, unconfirmed }
        let host = WindowGeometry.WindowMapping(
            id: 11, pid: 101, frame: CGRect(x: 40, y: 30, width: 400, height: 300),
            title: nil, width: 400, height: 300)
        let start = CGPoint(x: 140, y: 160), end = CGPoint(x: 180, y: 199)
        let foreign = AXUIElementCreateApplication(201)
        let original = AXUIElementCreateApplication(host.pid)
        let exactHit = NativeInputWindowHit(
            windowServer: .window(host.id), accessibility: nil, accessibilityElement: original)
        let request = try NativePointerIntent(
            unit: "pointer_sequence", kind: "drag",
            parameters: ["fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y], foreground: false)
        let sequence = try NativePointerEvents(
            request: request, from: start, to: end, viewport: host.frame.size, source: Input.source(),
            windowID: host.id, capturedDrag: true)

        let entry = try XCTUnwrap(NSEvent.enterExitEvent(
            with: .mouseEntered, location: start, modifierFlags: [], timestamp: 0, windowNumber: Int(host.id),
            context: nil, eventNumber: 0, trackingNumber: 61, userData: nil)?.cgEvent)
        let leave = try XCTUnwrap(NSEvent.enterExitEvent(
            with: .mouseExited, location: start, modifierFlags: [], timestamp: 0, windowNumber: Int(host.id),
            context: nil, eventNumber: 0, trackingNumber: 61, userData: nil)?.cgEvent)

        for exit in TrackingExit.allCases {
            let operation = NativeOperation(
                timeoutMs: 1000, writable: true,
                intent: try NativeIntent(["kind": "drag", "parameters": [:]], mode: "write"), target: [:],
                release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var posted = [(CGEventType, CGPoint)]()
            var positioned = false
            var preparedForeground = 0
            var submittedTrackingExit = false
            var trackingExitUnconfirmed = false
            var query = NativePointerRecipient.Queries()
            query.hit = { _, _ in foreign }
            query.actualPID = { CFEqual($0, original) ? host.pid : 201 }
            query.belongs = { hit, _, window in window.id == host.id && (CFEqual(hit, original) || positioned) }
            query.documentWindow = { _, _ in nil }
            query.webArea = { _, _, _ in nil }
            query.endpoint = { .init(element: $0, pid: 201, kind: .ordinaryApplication) }
            query.process = { .init(pid: $0, parent: host.pid, seconds: 1, microseconds: 0, executable: "/test") }
            let initial = try await NativePointerRecipient.resolveCapturedDrag(
                host, nativeWindow: nil, at: start, foregroundHit: nil, using: query)
            do {
                try await NativePointerRecipient.deliverWithCapturedDragRecovery(
                    nativeWindow: nil, using: query, sampleForeground: {
                        XCTAssertEqual(receipt.dispatch, "notDispatched")
                        XCTAssertFalse(posted.contains { $0.0 == .leftMouseDown })
                        if exit == .submitted { XCTAssertTrue(submittedTrackingExit) }
                        preparedForeground += 1
                        return (host, start, exactHit)
                    }, hasUnsubmittedTrackingExit: { trackingExitUnconfirmed }
                ) { recovered in
                    try await sequence.deliver(
                        check: { _, _ in }, post: { event, point in
                            posted.append((event.type, point))
                            if recovered == nil, event.type == .mouseMoved { positioned = true }
                        }, canRelease: { true }, skipped: { XCTFail("mouse-up cleanup is separate from tracking exit") },
                        onDispatch: {
                            receipt.dispatch = "unknown"
                            operation.recordInputDispatch()
                        }, onPosted: receipt.recordAccepted,
                        willPostPointerPreparation: receipt.recordNonRepeatablePreparation,
                        beforeFirstInput: { point, positioned in
                            guard positioned else { return }
                            if recovered == nil {
                                _ = try initial.recipient.recheckCapturedPosition(
                                    host: host, nativeWindow: nil, point: point, kind: .drag,
                                    windowHit: { exactHit }, using: query, allowForegroundDragRecovery: true)
                            }
                        }, onPairedGestureDelivered: { receipt.dispatch = "dispatched" },
                        beginTracking: { _ in
                            guard recovered == nil, exit != .none else { return nil }
                            receipt.recordNonRepeatablePreparation("enter original tracking region")
                            posted.append((entry.type, start))
                            return .init(awaitRegistration: {}, finish: { point in
                                XCTAssertEqual(point, start)
                                XCTAssertTrue(positioned)
                                submittedTrackingExit = exit == .submitted
                                if submittedTrackingExit { posted.append((leave.type, point)) }
                                return submittedTrackingExit
                            })
                        }, onUnconfirmedTrackingExit: {
                            trackingExitUnconfirmed = true
                            receipt.recordCleanupUnknown()
                        })
                }
                XCTAssertNotEqual(exit, .unconfirmed, "Unfinished preparation must not activate the original window")
            } catch let failure as NativePointerRecipient.IncompatibleBackgroundDragEndpoint {
                XCTAssertEqual(exit, .unconfirmed)
                BuildNativeFailureReceiptPass.run(
                    failure, kind: "pointer_sequence", foreground: false, id: "drag", op: operation, receipt: receipt)
                XCTAssertEqual(receipt.errorCode, .inputUnavailable)
                XCTAssertEqual(receipt.detail, failure.description)
            }
            let presses = posted.filter { $0.0 == .leftMouseDown }.map { $0.1 }
            let releases = posted.filter { $0.0 == .leftMouseUp }.map { $0.1 }
            XCTAssertEqual(presses, exit == .unconfirmed ? [] : [start])
            XCTAssertEqual(releases, exit == .unconfirmed ? [] : [end])
            XCTAssertEqual(preparedForeground, exit == .unconfirmed ? 0 : 1)
            XCTAssertEqual(receipt.dispatch, exit == .unconfirmed ? "notDispatched" : "dispatched")
            XCTAssertEqual(receipt.cleanup, exit == .unconfirmed ? "unknown" : "complete")
            XCTAssertEqual(operation.inputStarted, exit != .unconfirmed)
            if exit == .unconfirmed {
                XCTAssertEqual(posted.map { $0.0 }, [entry.type, .mouseMoved])
                XCTAssertEqual(receipt.acceptedCount, 0)
                XCTAssertNil(receipt.retryReason)
                XCTAssertEqual(receipt.preparation, ["enter original tracking region", "window-directed hover"])
            }
        }
    }

    @MainActor func testLiveWindowAncestorCanProveCapturedHostAfterItsAXProxyChanges() {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101,
            frame: CGRect(x: 40, y: 30, width: 400, height: 300), title: nil, width: 400, height: 300)
        let original = AXUIElementCreateApplication(101)
        let current = AXUIElementCreateApplication(102)
        let leaf = AXUIElementCreateApplication(303)
        var nativeChecks = 0

        func belongs(
            anchor: AXUIElement = original, windowID: CGWindowID = 11, pid: pid_t = 101,
            role: String = kAXWindowRole, cycles: Bool = false
        ) -> Bool {
            NativePointerRecipient.belongs(
                leaf, to: anchor, host: host, parent: {
                    if CFEqual($0, leaf) { return current }
                    return cycles ? leaf : nil
                }, nativeID: {
                    nativeChecks += 1
                    return CFEqual($0, current) ? windowID : nil
                }, publicPID: { _ in pid },
                role: { CFEqual($0, current) ? role : kAXButtonRole }
            )
        }

        XCTAssertTrue(belongs(anchor: current))
        XCTAssertEqual(nativeChecks, 0, "The unchanged proxy needs no extra native checks")
        XCTAssertTrue(belongs())
        XCTAssertFalse(belongs(windowID: 12))
        XCTAssertFalse(belongs(pid: 202))
        XCTAssertFalse(belongs(role: kAXButtonRole))
        XCTAssertFalse(belongs(cycles: true))
    }

    @MainActor func testHostAncestryUsesTheOriginalCallDeadline() {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: .init(x: 0, y: 0, width: 30, height: 30),
                                               title: nil, width: 30, height: 30)
        let leaf = AXUIElementCreateApplication(101), window = AXUIElementCreateApplication(102)
        var reads = 0
        let confirmed = RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime - 1) {
            NativePointerRecipient.belongs(leaf, to: window, host: host, parent: { _ in
                reads += 1
                return window
            })
        }
        XCTAssertFalse(confirmed)
        XCTAssertEqual(reads, 0)
    }

    @MainActor func testHostAncestryConfiguresTheProxyItActuallyReads() {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: .zero, title: nil, width: 1, height: 1)
        let leaf = AXUIElementCreateApplication(101), group = AXUIElementCreateApplication(102)
        let window = AXUIElementCreateApplication(103)
        var configured: AXUIElement?, requested = [AXUIElement]()
        let confirmed = RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.15) {
            NativePointerRecipient.belongs(leaf, to: window, host: host, parent: { node in
                XCTAssertTrue(configured === node)
                requested.append(node)
                return node === leaf ? group : window
            }, nativeID: { _ in XCTFail("the retained anchor suffices"); return nil }, configureTimeout: { node, timeout in
                if timeout == AXMessaging.timeoutSeconds { configured = nil }
                else {
                    XCTAssertGreaterThan(timeout, 0)
                    XCTAssertLessThanOrEqual(timeout, 0.15)
                    configured = node
                }
                return .success
            })
        }
        XCTAssertTrue(confirmed)
        XCTAssertEqual(requested, [leaf, group])
        XCTAssertNil(configured)
    }

    @MainActor func testCapturedFirstPressResamplesRecipientAfterItsOwnHover() async throws {
        try await assertCapturedInputResamplesRecipientAfterHover(.drag)
    }

    @MainActor func testCapturedFirstWheelResamplesRecipientAfterItsOwnHover() async throws {
        try await assertCapturedInputResamplesRecipientAfterHover(.scroll)
    }

    @MainActor private func assertCapturedInputResamplesRecipientAfterHover(
        _ kind: NativePointerIntent.Kind
    ) async throws {
        enum Transition: CaseIterable {
            case localToService, vanishedLocalToService, unknownToService, replacedLeaf, replacedLeafProxy
            case unknownAfterHover, serviceToLocal, serviceToScrollArea, otherService, restartedService
            case serviceToHostedWeb, hostedWebToService, hostedWebLeafReplaced
            case unlocatedToLocal, unlocatedToScrollArea, unlocatedToService, unlocatedToCoarse
            case unlocatedToUnsupported, remainsUnlocated
            case unlocatedToSibling, siblingLeafChanged, siblingProcessChanged, inexactSibling
            case systemControl, publicSystemControl, systemScrollArea, systemWindowRoot, systemSibling
            case systemForeignLeaf, systemOtherLocalLeaf
        }
        @MainActor final class State {
            var positioned = false
            var pressed = false
            var hitSamples = 0
            var windowHitSamples = 0
            var systemHitSamples = 0
        }
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101,
            frame: CGRect(x: 40, y: 30, width: 400, height: 300), title: nil, width: 400, height: 300)
        let start = CGPoint(x: 140, y: 160), end = CGPoint(x: 160, y: 180)
        let localControl = AXUIElementCreateApplication(101)
        let originalLeaf = AXUIElementCreateApplication(303)
        let replacementLeaf = AXUIElementCreateApplication(304)
        let otherLeaf = AXUIElementCreateApplication(305)
        let hostedLeaf = AXUIElementCreateApplication(307)
        let replacementHostedLeaf = AXUIElementCreateApplication(308)
        let hostedArea = AXUIElementCreateApplication(309)
        let service = AXUIElementCreateApplication(202)
        let otherService = AXUIElementCreateApplication(203)
        let siblingDocument = AXUIElementCreateApplication(310)
        let siblingTransitions: [Transition] = [
            .unlocatedToSibling, .siblingLeafChanged, .siblingProcessChanged, .inexactSibling,
        ]
        let systemTransitions: [Transition] = [
            .systemControl, .publicSystemControl, .systemScrollArea, .systemWindowRoot, .systemSibling, .systemForeignLeaf,
            .systemOtherLocalLeaf,
        ]
        let extraWindowProbes = systemTransitions + [
            .unlocatedToCoarse, .remainsUnlocated, .siblingLeafChanged, .siblingProcessChanged, .inexactSibling,
        ]
        let systemLookupExpected = systemTransitions.filter { $0 != .publicSystemControl && $0 != .systemSibling }

        for transition in Transition.allCases {
            let state = State()
            var query = NativePointerRecipient.Queries()
            query.hit = { _, point in
                XCTAssertEqual(point, start)
                XCTAssertFalse(state.pressed, "A held gesture must not look for a different endpoint")
                state.hitSamples += 1
                if !state.positioned {
                    switch transition {
                    case .localToService, .vanishedLocalToService: return localControl
                    case .unknownToService: return nil
                    case .hostedWebToService, .hostedWebLeafReplaced: return hostedLeaf
                    default: return originalLeaf
                    }
                }
                switch transition {
                case .replacedLeaf, .replacedLeafProxy: return replacementLeaf
                case .unknownAfterHover: return nil
                case .serviceToLocal, .serviceToScrollArea, .unlocatedToLocal, .unlocatedToScrollArea, .unlocatedToCoarse:
                    return localControl
                case .otherService, .siblingLeafChanged: return otherLeaf
                case .serviceToHostedWeb: return hostedLeaf
                case .hostedWebLeafReplaced: return replacementHostedLeaf
                default: return originalLeaf
                }
            }
            query.systemHit = { point in
                XCTAssertEqual(point, start)
                XCTAssertTrue(state.positioned)
                XCTAssertFalse(state.pressed)
                state.systemHitSamples += 1
                return transition == .systemForeignLeaf ? originalLeaf : localControl
            }
            query.actualPID = {
                if CFEqual($0, localControl) { return host.pid }
                if CFEqual($0, otherLeaf) { return transition == .siblingLeafChanged ? 303 : 306 }
                if CFEqual($0, hostedLeaf) { return 307 }
                if CFEqual($0, replacementHostedLeaf) { return 308 }
                if CFEqual($0, originalLeaf), state.positioned,
                    transition == .replacedLeaf || transition == .replacedLeafProxy { return nil }
                if CFEqual($0, originalLeaf), state.positioned, transition == .siblingProcessChanged { return 306 }
                if CFEqual($0, replacementLeaf), transition == .replacedLeafProxy { return 304 }
                return 303
            }
            query.role = {
                if CFEqual($0, hostedLeaf) || CFEqual($0, replacementHostedLeaf) { return kAXStaticTextRole }
                if [.unlocatedToCoarse, .systemWindowRoot].contains(transition), CFEqual($0, localControl) {
                    return kAXWindowRole
                }
                if [.unlocatedToScrollArea, .serviceToScrollArea, .systemScrollArea].contains(transition),
                    CFEqual($0, localControl)
                {
                    return kAXScrollAreaRole
                }
                return transition == .vanishedLocalToService && state.positioned ? nil : kAXButtonRole
            }
            query.belongs = { hit, _, _ in
                if systemTransitions.contains(transition) {
                    return transition != .systemOtherLocalLeaf && CFEqual(hit, localControl)
                }
                if siblingTransitions.contains(transition) { return false }
                switch transition {
                case .unlocatedToLocal, .unlocatedToScrollArea, .unlocatedToService, .unlocatedToCoarse, .unlocatedToUnsupported:
                    return state.positioned
                case .remainsUnlocated: return false
                default: return true
                }
            }
            query.documentWindow = { _, _ in
                state.positioned && siblingTransitions.contains(transition) ? siblingDocument : nil
            }
            query.webArea = { element, window, actual in
                guard CFEqual(element, hostedLeaf) || CFEqual(element, replacementHostedLeaf) else { return nil }
                XCTAssertEqual(window.id, host.id)
                XCTAssertEqual(window.pid, host.pid)
                XCTAssertEqual(actual, CFEqual(element, hostedLeaf) ? 307 : 308)
                return hostedArea
            }
            query.endpoint = {
                if transition == .unlocatedToUnsupported { return nil }
                if siblingTransitions.contains(transition) { XCTFail("A sibling cannot supply the recipient"); return nil }
                if CFEqual($0, otherLeaf) { return .init(element: otherService, pid: 203, kind: .prohibitedApplication) }
                return .init(element: service, pid: 202, kind: .prohibitedApplication)
            }
            query.windowID = {
                if CFEqual($0, siblingDocument) { return 19 }
                if CFEqual($0, hostedLeaf) || CFEqual($0, replacementHostedLeaf) || CFEqual($0, hostedArea) {
                    return host.id
                }
                return CFEqual($0, otherService) ? 23 : 22
            }
            query.process = {
                let restarted = $0 == 202 && transition == .restartedService && state.positioned
                return .init(pid: $0, parent: host.pid, seconds: restarted ? 2 : 1, microseconds: 0, executable: "/test")
            }
            query.mapping = { id in
                if id == 19 {
                    let frame = transition == .inexactSibling ? host.frame.offsetBy(dx: 500, dy: 0) : host.frame
                    return .init(id: id, pid: host.pid, frame: frame)
                }
                return .init(id: id, pid: id == 22 ? 202 : 203, frame: host.frame)
            }

            var recipient = try NativePointerRecipient.resolve(
                host, nativeWindow: nil, element: nil, at: start, using: query, capturedPositionPhase: .beforePositioning)
            var eventWindow = recipient.eventWindow
            let parameters: [String: Any] = kind == .drag
                ? ["fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y]
                : ["x": start.x, "y": start.y, "direction": "down", "pages": 0.5]
            let intent = try NativePointerIntent(
                unit: "pointer_sequence", kind: kind.rawValue, parameters: parameters, foreground: false)
            let sequence = try NativePointerEvents(
                request: intent, from: start, to: kind == .drag ? end : nil, viewport: host.frame.size,
                source: Input.source(), windowID: eventWindow.id, positionBeforeGesture: kind == .scroll)
            var events = [(CGEventType, CGWindowID)]()
            var dispatches = 0
            var failure: DriverError?
            do {
                try await sequence.deliver(check: { _, held in
                    eventWindow = try recipient.validate(host: host, continuingDrag: held, using: query)
                }, post: { event, point in
                    BackgroundEvents.addressPointerEvent(event, window: eventWindow, point: point)
                    let id = CGWindowID(event.getIntegerValueField(CGEventField(rawValue: 51)!))
                    XCTAssertEqual(event.location, point)
                    XCTAssertEqual(event.getIntegerValueField(.eventTargetUnixProcessID), Int64(eventWindow.pid))
                    events.append((event.type, id))
                    if event.type == .mouseMoved { state.positioned = true }
                    if event.type == .scrollWheel {
                        XCTAssertEqual(event.getIntegerValueField(.scrollWheelEventPointDeltaAxis1), -150)
                        XCTAssertEqual(event.getIntegerValueField(.scrollWheelEventPointDeltaAxis2), 0)
                    }
                    if event.type == .leftMouseDown || event.type == .scrollWheel { state.pressed = true }
                }, canRelease: {
                    recipient.canRelease(using: query)
                }, skipped: { XCTFail("The original mouse-up was lost") }, onDispatch: { dispatches += 1 }, onPosted: {},
                    beforeFirstInput: { point, positioned in
                        guard positioned else { return }
                        recipient = try recipient.recheckCapturedPosition(
                            host: host, nativeWindow: nil, point: point, kind: kind, windowHit: {
                                XCTAssertTrue(state.positioned)
                                XCTAssertFalse(state.pressed)
                                state.windowHitSamples += 1
                                if transition == .publicSystemControl {
                                    return .init(windowServer: .unavailable, accessibility: .window(host.id),
                                                 accessibilityElement: localControl)
                                }
                                if transition == .systemSibling { return .init(windowServer: .window(19), accessibility: nil) }
                                if systemTransitions.contains(transition) {
                                    return .init(windowServer: .window(host.id), accessibility: nil)
                                }
                                return .init(windowServer: .noWindow, accessibility: nil)
                            }, using: query)
                    })
            } catch let error as DriverError {
                failure = error
            }
            XCTAssertEqual(state.hitSamples, 2, "\(transition)")
            let needsWindowHit = extraWindowProbes.contains(transition) || (transition == .unlocatedToScrollArea && kind == .drag)
            XCTAssertEqual(state.windowHitSamples, needsWindowHit ? 1 : 0, "\(transition)")
            XCTAssertEqual(state.systemHitSamples, systemLookupExpected.contains(transition) ? 1 : 0, "\(transition)")
            XCTAssertEqual(events.first?.0, .mouseMoved, "\(transition)")
            if siblingTransitions.contains(transition) {
                XCTAssertEqual(events.first?.1, host.id, "Positioning must stay tied to the captured host")
            }
            switch transition {
            case .unlocatedToLocal, .unlocatedToScrollArea, .unlocatedToService, .unlocatedToCoarse, .unlocatedToUnsupported,
                 .remainsUnlocated:
                XCTAssertEqual(events.first?.1, host.id, "Provisional positioning stays in the exact captured host")
            default: break
            }
            switch transition {
            case .unlocatedToScrollArea, .systemScrollArea:
                if kind == .scroll {
                    XCTAssertNil(failure, "\(transition)")
                    XCTAssertEqual(events.map { $0.0 }, [.mouseMoved, .scrollWheel], "\(transition)")
                    XCTAssertEqual(events.last?.1, host.id, "\(transition)")
                    XCTAssertEqual(dispatches, 1, "\(transition)")
                } else {
                    XCTAssertEqual(failure?.code, .inputUnavailable, "\(transition)")
                    XCTAssertEqual(events.map { $0.0 }, [.mouseMoved], "\(transition)")
                    XCTAssertEqual(dispatches, 0, "\(transition)")
                }
            case .localToService, .vanishedLocalToService, .serviceToLocal, .otherService, .restartedService,
                 .serviceToHostedWeb, .hostedWebToService, .unlocatedToCoarse, .unlocatedToUnsupported, .remainsUnlocated,
                 .siblingLeafChanged, .siblingProcessChanged, .inexactSibling, .systemWindowRoot, .systemSibling,
                 .systemForeignLeaf, .systemOtherLocalLeaf:
                XCTAssertEqual(failure?.code, .inputUnavailable, "\(transition)")
                XCTAssertEqual(events.count, 1, "\(transition)")
                XCTAssertEqual(dispatches, 0, "\(transition)")
            case .unknownToService, .replacedLeaf, .replacedLeafProxy, .unknownAfterHover, .hostedWebLeafReplaced, .serviceToScrollArea,
                 .unlocatedToLocal, .unlocatedToService, .unlocatedToSibling, .systemControl, .publicSystemControl:
                XCTAssertNil(failure, "\(transition)")
                let hostTransitions: [Transition] = [
                    .hostedWebLeafReplaced, .unlocatedToLocal, .unlocatedToSibling, .systemControl, .publicSystemControl,
                ]
                let windowID: CGWindowID = hostTransitions.contains(transition) ? host.id : 22
                if kind == .drag {
                    XCTAssertEqual(events.filter { $0.0 == .leftMouseDown }.map { $0.1 }, [windowID], "\(transition)")
                    XCTAssertEqual(events.filter { $0.0 == .leftMouseUp }.map { $0.1 }, [windowID], "\(transition)")
                } else {
                    XCTAssertEqual(events.map { $0.0 }, [.mouseMoved, .scrollWheel], "\(transition)")
                    XCTAssertEqual(dispatches, 1, "\(transition)")
                }
                XCTAssertTrue(events.dropFirst().allSatisfy { $0.1 == windowID }, "\(transition)")
            }
        }
    }

    @MainActor func testCapturedPointDiscardsOnlyProvenSiblingServiceHit() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101,
            frame: CGRect(x: 40, y: 30, width: 400, height: 300), title: nil, width: 400, height: 300)
        let point = CGPoint(x: 100, y: 130)
        let serviceHit = AXUIElementCreateApplication(202)
        let sibling = AXUIElementCreateApplication(303)
        var query = NativePointerRecipient.Queries()
        query.hit = { _, _ in serviceHit }
        query.actualPID = { _ in 202 }
        query.belongs = { _, _, _ in false }
        query.documentWindow = { _, _ in sibling }
        query.windowID = { CFEqual($0, sibling) ? 12 : nil }
        query.mapping = { .init(id: $0, pid: host.pid, frame: host.frame) }
        query.webArea = { _, _, _ in nil }
        query.endpoint = { _ in XCTFail("A sibling cannot become the event recipient"); return nil }

        func resolve(element: AXUIElement? = nil) throws -> NativePointerRecipient {
            try NativePointerRecipient.resolve(host, nativeWindow: nil, element: element, at: point, using: query)
        }
        let recipient = try resolve()
        XCTAssertEqual(recipient.eventWindow.id, host.id)
        XCTAssertEqual(recipient.eventWindow.pid, host.pid)
        XCTAssertFalse(recipient.isRemote)
        XCTAssertThrowsError(try resolve(element: serviceHit))

        // A service's own backing window cannot establish a different presenting document.
        query.mapping = { .init(id: $0, pid: 202, frame: host.frame) }
        XCTAssertThrowsError(try resolve())
        query.documentWindow = { _, _ in nil }
        XCTAssertThrowsError(try resolve())
        XCTAssertThrowsError(try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: serviceHit, at: point, using: query, capturedPositionPhase: .beforePositioning))
        query.belongs = { _, _, _ in true }
        query.endpoint = { _ in nil }
        XCTAssertThrowsError(try resolve())
        XCTAssertThrowsError(try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: nil, at: point, using: query, capturedPositionPhase: .beforePositioning))

        query.windowID = { _ in 22 }
        query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
        query.process = { .init(pid: $0, parent: host.pid, seconds: 1, microseconds: 0, executable: "/test") }
        let remote = try resolve()
        XCTAssertTrue(remote.isRemote)
        XCTAssertEqual(remote.eventWindow.id, 22)
        XCTAssertEqual(remote.eventWindow.pid, 202)
    }

    @MainActor func testHeldCapturedDragKeepsTheRemoteWindowAfterItsPressReplacesTheLeaf() async throws {
        @MainActor final class ReceiverState {
            var leafPresent = true
            var leafReads = 0
            var endpointReads = 0
            var hostIncarnation: UInt64 = 1
            var serviceIncarnation: UInt64 = 1
            var destination: NativeInputWindowQuery.CatalogueWindow

            init(frame: CGRect) { destination = .init(id: 22, pid: 202, frame: frame) }
        }
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101,
            frame: CGRect(x: 40, y: 30, width: 400, height: 300), title: nil, width: 400, height: 300)
        let start = CGPoint(x: 140, y: 160), end = CGPoint(x: 160, y: 180)
        let serviceElement = AXUIElementCreateApplication(303)
        let serviceEndpoint = AXUIElementCreateApplication(202)
        let state = ReceiverState(frame: host.frame)
        var query = NativePointerRecipient.Queries()
        query.webArea = { _, _, _ in nil }
        query.actualPID = { _ in
            state.leafReads += 1
            return state.leafPresent ? 303 : nil
        }
        query.belongs = { _, _, _ in state.leafPresent }
        query.windowID = { _ in state.leafPresent ? 22 : nil }
        query.endpoint = { _ in
            state.endpointReads += 1
            return state.leafPresent ? .init(element: serviceEndpoint, pid: 202, kind: .prohibitedApplication) : nil
        }
        query.process = { pid in
            let incarnation: UInt64
            switch pid {
            case host.pid: incarnation = state.hostIncarnation
            case 202: incarnation = state.serviceIncarnation
            default: incarnation = 1
            }
            return .init(pid: pid, parent: host.pid, seconds: incarnation, microseconds: 0, executable: "/test")
        }
        query.mapping = { _ in state.destination }
        let recipient = try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: serviceElement, at: start, using: query)
        var window = recipient.eventWindow
        let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
            "fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y], foreground: false)
        let sequence = try NativePointerEvents(
            request: intent, from: start, to: end, viewport: host.frame.size,
            source: Input.source(), windowID: window.id, positionBeforeGesture: false)
        var posted = [(type: CGEventType, id: CGWindowID, local: CGPoint)]()
        var readsAtDown = 0
        let moved = host.frame.offsetBy(dx: 35, dy: 25)
        do {
            try await sequence.deliver(check: { _, held in
                window = try recipient.validate(host: host, continuingDrag: held, using: query)
            }, post: { event, point in
                posted.append((event.type, window.id, BackgroundEvents.pointerLocation(point, window: window)))
                if event.type == .leftMouseDown {
                    // A service can replace its leaf while continuing the already-started
                    // gesture in the same window, even if that window has moved.
                    readsAtDown = state.leafReads
                    state.leafPresent = false
                    state.destination = .init(id: 22, pid: 202, frame: moved)
                }
            }, canRelease: {
                window = recipient.releaseWindow(host: host, lastConfirmed: window, using: query)
                return recipient.canRelease(using: query)
            }, skipped: { XCTFail("the original release is still addressable") }, onDispatch: {}, onPosted: {})
        } catch {
            XCTFail("original window could not continue the drag: \(error)")
        }
        XCTAssertGreaterThan(readsAtDown, 0)
        XCTAssertEqual(state.leafReads, readsAtDown)
        XCTAssertEqual(posted.filter { $0.type == .leftMouseDown }.count, 1)
        XCTAssertGreaterThan(posted.filter { $0.type == .leftMouseDragged }.count, 1)
        XCTAssertEqual(posted.filter { $0.type == .leftMouseUp }.count, 1)
        XCTAssertEqual(posted.last?.type, .leftMouseUp)
        XCTAssertEqual(posted.last?.local, CGPoint(x: 85, y: 125))
        XCTAssertTrue(posted.allSatisfy { $0.id == 22 })

        // The exact old hit is still required before a different requested down.
        XCTAssertThrowsError(try recipient.validate(host: host, using: query))
        let originalDestination = state.destination
        func checkStopped() {
            XCTAssertThrowsError(try recipient.validate(host: host, continuingDrag: true, using: query)) {
                XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
            }
        }
        state.destination = .init(id: 23, pid: 202, frame: moved)
        checkStopped()
        state.destination = .init(id: 22, pid: 303, frame: moved)
        checkStopped()
        state.destination = originalDestination
        state.serviceIncarnation = 2
        checkStopped()
        // The old pre-down ordering still rejects a dead service before asking its endpoint.
        state.leafPresent = true
        let endpointReads = state.endpointReads
        XCTAssertThrowsError(try recipient.validate(host: host, using: query))
        XCTAssertEqual(state.endpointReads, endpointReads)
        state.serviceIncarnation = 1
        state.hostIncarnation = 2
        checkStopped()
    }

    @MainActor func testLocalCaptureReleasesTheOriginalDeviceThroughMovementButNotItsConfirmedEnd() {
        let original = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 120, height: 90),
                                                   title: nil, width: 120, height: 90)
        let owner = NativeProcessIdentity(pid: 101, parent: 1, seconds: 1, microseconds: 0, executable: "/probe")
        var query = NativePointerRecipient.Queries()
        query.process = { _ in owner }
        func permits(_ proof: CGWindowID?) -> Bool {
            NativePointerRecipient.canReleaseLocal(original, process: owner, capturedPublicWindow: proof, using: query)
        }
        query.catalogue = { .present(.init(id: $0, pid: 101, frame: original.frame.offsetBy(dx: 10, dy: 20))) }
        XCTAssertTrue(permits(11))
        query.catalogue = { _ in .unavailable }
        XCTAssertTrue(permits(11))
        query.catalogue = { .present(.init(id: $0, pid: 999, frame: nil)) }
        XCTAssertFalse(permits(11))
        query.catalogue = { _ in .absent }
        XCTAssertFalse(permits(11))
        XCTAssertTrue(permits(nil), "An AX-only address was never publicly enumerated")
        XCTAssertTrue(permits(88), "The parent's public address gives no coverage over an attached editor")
        query.process = { _ in nil }
        XCTAssertFalse(permits(nil))
    }

    @MainActor func testPointerReleaseHonorsAnEndedPublicServiceWindowAndRetainsPostedProgress() async throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 120, height: 90),
                                               title: nil, width: 120, height: 90)
        let point = CGPoint(x: 35, y: 20)
        let leaf = AXUIElementCreateApplication(202)
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "click",
                                              parameters: ["x": 35, "y": 20], foreground: false)
        for endsAfterDown in [false, true] {
            var query = NativePointerRecipient.Queries()
            query.webArea = { _, _, _ in nil }
            query.actualPID = { _ in 202 }
            query.belongs = { _, _, _ in true }
            query.windowID = { _ in 22 }
            query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
            query.process = { .init(pid: $0, parent: host.pid, seconds: 1, microseconds: 0, executable: "/fixture") }
            var oldDeviceExists = true
            query.catalogue = { oldDeviceExists ? .present(.init(id: $0, pid: 202, frame: host.frame)) : .absent }
            let recipient = try NativePointerRecipient.resolve(host, nativeWindow: nil, element: leaf,
                at: point, using: query, singleLeftClick: true)
            let sequence = try NativePointerEvents(request: request, from: point, to: nil, viewport: host.frame.size,
                source: try XCTUnwrap(CGEventSource(stateID: .privateState)), windowID: 22, positionBeforeGesture: false)
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var events: [CGEventType] = []
            do {
                try await sequence.deliver(check: { _, _ in }, post: { event, _ in
                    events.append(event.type)
                    if event.type == .leftMouseDown { oldDeviceExists = !endsAfterDown }
                }, canRelease: { recipient.canRelease(using: query) }, skipped: receipt.recordCleanupUnknown,
                   onDispatch: { receipt.dispatch = "unknown" }, onPosted: receipt.recordAccepted,
                   onPairedGestureDelivered: { receipt.dispatch = "dispatched" }, sleep: { _ in })
            } catch {
                receipt.recordFailure(error)
            }
            XCTAssertEqual(events, endsAfterDown ? [.leftMouseDown] : [.leftMouseDown, .leftMouseUp])
            XCTAssertEqual(receipt.dispatch, endsAfterDown ? "partial" : "dispatched")
            XCTAssertEqual(receipt.cleanup, endsAfterDown ? "unknown" : "complete")
        }
    }

    @MainActor func testDragReleaseKeepsLastConfirmedRemoteOriginWhenLiveBoundsAreUnavailable() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101,
            frame: CGRect(x: 40, y: 30, width: 400, height: 300), title: nil, width: 400, height: 300)
        let serviceElement = AXUIElementCreateApplication(202)
        var query = NativePointerRecipient.Queries()
        query.webArea = { _, _, _ in nil }
        query.actualPID = { _ in 202 }
        query.belongs = { _, _, _ in true }
        query.windowID = { _ in 22 }
        query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
        query.process = { .init(pid: $0, parent: host.pid, seconds: 1, microseconds: 0, executable: "/test") }
        query.mapping = { .init(id: $0, pid: 202, frame: host.frame) }
        let screenPoint = CGPoint(x: 140, y: 160)
        let recipient = try NativePointerRecipient.resolve(
            host, nativeWindow: nil, element: serviceElement, at: screenPoint, using: query)

        let movedFrame = host.frame.offsetBy(dx: 35, dy: 25)
        query.mapping = { .init(id: $0, pid: 202, frame: movedFrame) }
        let lastHeldFrame = try recipient.validate(host: host, using: query)
        XCTAssertEqual(lastHeldFrame.frame, movedFrame)

        query.mapping = { _ in nil }
        let release = recipient.releaseWindow(host: host, lastConfirmed: lastHeldFrame, using: query)
        XCTAssertTrue(recipient.canRelease(using: query))
        XCTAssertEqual(release.id, 22)
        XCTAssertEqual(release.pid, 202)
        XCTAssertEqual(BackgroundEvents.pointerLocation(screenPoint, window: release), CGPoint(x: 65, y: 105))

        let newFrame = movedFrame.offsetBy(dx: 3, dy: 4)
        query.mapping = { .init(id: $0, pid: 202, frame: newFrame) }
        let refreshed = recipient.releaseWindow(host: host, lastConfirmed: lastHeldFrame, using: query)
        XCTAssertEqual(refreshed.frame, newFrame)

        func missingHost() throws -> WindowGeometry.WindowMapping {
            throw ObservationChanged("the drag closed the captured host")
        }
        let withoutHost = recipient.releaseWindow(host: try? missingHost(), lastConfirmed: lastHeldFrame, using: query)
        XCTAssertEqual(withoutHost.id, 22)
        XCTAssertEqual(withoutHost.pid, 202)
        XCTAssertEqual(withoutHost.frame, newFrame)
        XCTAssertEqual(BackgroundEvents.pointerLocation(screenPoint, window: withoutHost), CGPoint(x: 62, y: 101))

        query.mapping = { _ in nil }
        XCTAssertEqual(recipient.releaseWindow(host: try? missingHost(), lastConfirmed: lastHeldFrame, using: query).frame,
                       movedFrame)
        query.mapping = { .init(id: $0, pid: 303, frame: newFrame) }
        let foreignOwner = recipient.releaseWindow(host: host, lastConfirmed: lastHeldFrame, using: query)
        XCTAssertEqual(foreignOwner.frame, movedFrame)
        XCTAssertEqual(foreignOwner.pid, 202)
        XCTAssertEqual(recipient.releaseWindow(host: try? missingHost(), lastConfirmed: lastHeldFrame, using: query).frame,
                       movedFrame)
        query.mapping = { .init(id: $0 + 1, pid: 202, frame: newFrame) }
        XCTAssertEqual(recipient.releaseWindow(host: try? missingHost(), lastConfirmed: lastHeldFrame, using: query).frame,
                       movedFrame)

        query.process = { .init(pid: $0, parent: host.pid, seconds: 2, microseconds: 0, executable: "/test") }
        query.mapping = { _ in XCTFail("a recycled recipient process cannot borrow the original window"); return nil }
        XCTAssertEqual(recipient.releaseWindow(host: try? missingHost(), lastConfirmed: lastHeldFrame, using: query).frame,
                       movedFrame)
        XCTAssertFalse(recipient.canRelease(using: query))
    }
}
