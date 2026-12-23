// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePointerAddressCapabilityTests: XCTestCase {
    func testCapturedWheelSamplesAStableLeafRoleOncePerHitAndRetainsTheMissingValueFallback() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 200, height: 100),
            title: nil, width: 200, height: 100)
        let window = AXUIElementCreateApplication(101), leaf = AXUIElementCreateApplication(102)
        let point = CGPoint(x: 80, y: 30)
        for missing in [false, true] {
            var query = NativePointerRecipient.Queries()
            var positioned = false
            var roles = [Bool](), paths = [Bool]()
            query.hit = { _, _ in leaf }
            query.actualPID = { _ in host.pid }
            query.serviceReads = { deadline in
                var reads = NativeHostedPointerContent.Reads(deadline: deadline)
                reads.timeout = { _, _ in .success }
                reads.children = { _, _, _ in XCTFail("An ordinary control has no hosted search"); return [] }
                return reads
            }
            query.role = { node in
                XCTAssertTrue(CFEqual(node, leaf))
                roles.append(positioned)
                if missing && !positioned && roles.count == 1 { return nil }
                return positioned ? kAXStaticTextRole : kAXTextFieldRole
            }
            query.belongs = { _, _, _ in paths.append(positioned); return true }
            let wheel = try NativePointerRecipient.resolve(
                host, nativeWindow: window, element: nil, at: point, using: query,
                capturedPositionPhase: .beforePositioning, capturedWheel: true)
            positioned = true
            let current = try wheel.recheckCapturedPosition(host: host, nativeWindow: window, point: point, kind: .scroll,
                windowHit: { XCTFail(); return .init(windowServer: .noWindow, accessibility: nil) }, using: query)
            XCTAssertEqual(current.eventWindow.id, host.id)
            XCTAssertEqual(roles, missing ? [false, false, true] : [false, true])
            XCTAssertEqual(paths, [false], "The post-hover static text must not inherit the earlier control role")
        }
    }

    func testCapturedWheelKeepsOneRolePerWindowOrGroupWithoutLosingHostQualification() throws {
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: CGRect(x: 0, y: 0, width: 200, height: 100),
            title: nil, width: 200, height: 100)
        let window = AXUIElementCreateApplication(101), group = AXUIElementCreateApplication(102)
        for isWindow in [false, true] {
            let target = isWindow ? window : group
            var roles = 0, subroles = 0, paths = 0
            var query = NativePointerRecipient.Queries()
            query.hit = { _, _ in target }
            query.actualPID = { _ in host.pid }
            query.role = { node in
                XCTAssertTrue(CFEqual(node, target))
                roles += 1
                return isWindow ? kAXWindowRole : kAXGroupRole
            }
            let readRole = query.role
            query.belongs = { _, _, _ in paths += 1; return true }
            query.serviceReads = { deadline in
                var reads = NativeHostedPointerContent.Reads(deadline: deadline)
                reads.timeout = { _, _ in .success }
                reads.attribute = { node, key in
                    if key == kAXRoleAttribute { return readRole(node) as CFString? }
                    if key == kAXSubroleAttribute { subroles += 1; return "AXUnknown" as CFString }
                    return nil
                }
                return reads
            }
            let wheel = try NativePointerRecipient.resolve(
                host, nativeWindow: window, element: nil, at: CGPoint(x: 80, y: 30), using: query,
                capturedPositionPhase: .beforePositioning, capturedWheel: true)
            XCTAssertEqual(wheel.eventWindow.id, host.id)
            XCTAssertEqual(roles, 1)
            XCTAssertEqual(subroles, isWindow ? 0 : 1)
            XCTAssertEqual(paths, isWindow ? 0 : 1)
        }
    }

    func testCapturedWheelFindsTheScrollViewportInsideItsOriginalHostingView() throws {
        let frame = CGRect(x: 0, y: 0, width: 200, height: 100), point = CGPoint(x: 140, y: 50)
        let side = CGRect(x: 0, y: 0, width: 60, height: 100)
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: frame, title: nil, width: 200, height: 100)
        let window = AXUIElementCreateApplication(101), hosting = AXUIElementCreateApplication(102)
        let area = AXUIElementCreateApplication(202), sidebar = AXUIElementCreateApplication(103)
        var otherFrame = side, serviceFrame = frame, originalArea = [area]
        var actual: pid_t = 202, sidebarPID = host.pid
        var q = NativePointerRecipient.Queries()
        q.hit = { _, _ in hosting }
        q.role = { CFEqual($0, hosting) ? kAXGroupRole : kAXScrollAreaRole }
        q.actualPID = { node in
            if CFEqual(node, area) { return actual }
            return CFEqual(node, sidebar) ? sidebarPID : host.pid
        }
        q.belongs = { _, _, _ in true }
        q.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        q.webArea = { _, _, _ in nil }
        q.endpoint = { .init(element: $0, pid: actual, kind: .prohibitedApplication) }
        q.windowID = { _ in 22 }
        q.mapping = { .init(id: $0, pid: actual, frame: serviceFrame) }
        let role = q.role, pid = q.actualPID
        q.serviceReads = { deadline in
            var reads = NativeHostedPointerContent.Reads(deadline: deadline)
            reads.timeout = { _, _ in .success }
            reads.process = pid
            reads.children = { node, _, _ in
                XCTAssertTrue(CFEqual(node, hosting), "Wheel resolution does not enumerate viewport rows")
                return originalArea + [sidebar]
            }
            reads.attribute = { node, key in
                let bounds = CFEqual(node, sidebar) ? otherFrame : frame
                switch key {
                case kAXRoleAttribute: return role(node) as CFString?
                case kAXSubroleAttribute: return "AXHostingView" as CFString
                case kAXPositionAttribute:
                    var origin = bounds.origin
                    return AXValueCreate(.cgPoint, &origin)
                case kAXSizeAttribute:
                    var size = bounds.size
                    return AXValueCreate(.cgSize, &size)
                default: return nil
                }
            }
            return reads
        }
        func positioned(_ initial: NativePointerRecipient, _ kind: NativePointerIntent.Kind = .scroll) throws -> NativePointerRecipient {
            try initial.recheckCapturedPosition(host: host, nativeWindow: window, point: point, kind: kind,
                windowHit: { .init(windowServer: .noWindow, accessibility: nil) }, using: q)
        }
        let initial = try NativePointerRecipient.resolve(host, nativeWindow: window, element: nil, at: point, using: q)
        let wheel = try positioned(initial)
        XCTAssertEqual(wheel.eventWindow.id, 22)
        let beforeMove = try NativePointerRecipient.resolve(
            host, nativeWindow: window, element: nil, at: point, using: q,
            capturedPositionPhase: .beforePositioning, capturedWheel: true)
        XCTAssertEqual(beforeMove.eventWindow.id, wheel.eventWindow.id, "The move and wheel belong to one receiver")
        q.hit = { _, _ in nil }
        XCTAssertEqual(try positioned(beforeMove).eventWindow.id, 22, "The original hosting view still proves the live viewport")
        q.hit = { _, _ in hosting }
        XCTAssertEqual(try positioned(initial, .drag).eventWindow.id, host.id)
        otherFrame = frame
        XCTAssertThrowsError(try positioned(initial), "An overlapping local viewport has a different receiver")
        sidebarPID = actual
        XCTAssertEqual(try positioned(initial).eventWindow.id, 22, "Two viewports may name the same transport endpoint")
        sidebarPID = host.pid
        otherFrame = side
        serviceFrame = side
        XCTAssertThrowsError(try positioned(initial), "The service window itself must contain the point")
        serviceFrame = frame
        originalArea = []
        q.hit = { _, _ in nil }
        XCTAssertThrowsError(try positioned(wheel), "A missing hit and a withdrawn viewport cannot validate the old service")
        q.hit = { _, _ in hosting }
        XCTAssertThrowsError(try positioned(wheel), "A withdrawn hosted viewport cannot receive a wheel")
        XCTAssertEqual(try positioned(initial).eventWindow.id, host.id)
        originalArea = [area]
        actual = host.pid
        XCTAssertEqual(try positioned(initial).eventWindow.id, host.id)
        q.hit = { _, _ in nil }
        XCTAssertEqual(try positioned(initial).eventWindow.id, host.id)
    }

    func testIndependentForeignWindowOwnerConflictsOnlyWithAnOriginalContentHit() throws {
        let frame = CGRect(x: 0, y: 0, width: 80, height: 40)
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: frame, title: nil, width: 80, height: 40)
        let window = AXUIElementCreateApplication(101), content = AXUIElementCreateApplication(202)
        let point = CGPoint(x: 25, y: 20)
        var query = NativePointerRecipient.Queries()
        query.hit = { _, _ in content }
        query.actualPID = { _ in nil }
        query.windowID = { _ in 22 }
        query.belongs = { _, _, _ in true }
        query.catalogue = { .present(.init(id: $0, pid: 202, frame: frame)) }
        func address(element: AXUIElement? = nil) throws -> CGWindowID {
            let recipient = try NativePointerRecipient.resolve(
                host, nativeWindow: window, element: element, at: point, using: query, singleLeftClick: true)
            return try recipient.validate(host: host, pressPoint: point, using: query).id
        }
        for element in [nil, content] {
            do { XCTFail("Foreign window 22 validated presenter window \(try address(element: element))") }
            catch let error as DriverError { XCTAssertEqual(error.code, .inputUnavailable) }
        }
        query.belongs = { _, _, _ in false }
        XCTAssertEqual(try address(), host.id, "An app-wide hit outside the original window cannot rebind its visual point")
        query.belongs = { _, _, _ in true }
        query.catalogue = { .present(.init(id: $0, pid: host.pid, frame: frame)) }
        XCTAssertEqual(try address(), host.id)
        query.catalogue = { _ in .absent }
        XCTAssertEqual(try address(), host.id, "A different unlisted number does not itself establish a foreign owner")
        query.windowID = { _ in nil }
        query.catalogue = { _ in XCTFail("No separate address to query"); return .unavailable }
        XCTAssertEqual(try address(), host.id)
    }

    func testLosingAnObservedServicePIDBeforeDownDoesNotSelectThePresenter() throws {
        let frame = CGRect(x: 0, y: 0, width: 80, height: 40), point = CGPoint(x: 20, y: 20)
        let host = WindowGeometry.WindowMapping(id: 11, pid: 101, frame: frame, title: nil, width: 80, height: 40)
        let window = AXUIElementCreateApplication(101), leaf = AXUIElementCreateApplication(202)
        var query = NativePointerRecipient.Queries()
        query.webArea = { _, _, _ in nil }
        query.belongs = { _, _, _ in true }
        query.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture") }
        query.endpoint = { .init(element: $0, pid: 202, kind: .prohibitedApplication) }
        query.windowID = { _ in 22 }
        query.catalogue = { .present(.init(id: $0, pid: 202, frame: frame)) }
        var reads = NativeHostedPointerContent.Reads(deadline: .infinity)
        reads.timeout = { _, _ in .success }
        reads.children = { node, _, _ in CFEqual(node, window) ? [leaf] : [] }
        reads.attribute = { node, key in
            switch key {
            case kAXPositionAttribute:
                var origin = frame.origin
                return AXValueCreate(.cgPoint, &origin)
            case kAXSizeAttribute:
                var size = frame.size
                return AXValueCreate(.cgSize, &size)
            case kAXRoleAttribute: return (CFEqual(node, window) ? kAXWindowRole : kAXRowRole) as CFString
            default: return nil
            }
        }
        query.role = { [reads] in reads.attribute($0, kAXRoleAttribute) as? String }
        func address() throws -> CGWindowID {
            let receiver = try NativePointerRecipient.resolve(
                host, nativeWindow: window, element: nil, at: point, using: query, singleLeftClick: true)
            return try receiver.validate(host: host, pressPoint: point, using: query).id
        }
        for coarse in [false, true] {
            var leafSamples = 0
            query.hit = { _, _ in coarse ? window : leaf }
            query.actualPID = { node in
                guard CFEqual(node, leaf) else { return host.pid }
                leafSamples += 1
                return leafSamples == 1 ? 202 : nil
            }
            var contentReads = reads
            contentReads.process = query.actualPID
            query.hostedContent = { [contentReads] root, location, presenter, _ in
                try NativeHostedPointerContent.find(root, at: location, presenter: presenter, using: contentReads)
            }
            do {
                let destination = try address()
                XCTFail("A confirmed service with lost addressing validated window \(destination), coarse=\(coarse)")
            } catch let error as DriverError {
                XCTAssertTrue([.staleTarget, .inputUnavailable].contains(error.code))
            }
            XCTAssertGreaterThanOrEqual(leafSamples, 1)
        }
        query.hit = { _, _ in leaf }
        query.actualPID = { _ in 202 }
        XCTAssertEqual(try address(), 22)
        query.windowID = { _ in nil }
        XCTAssertThrowsError(try address(), "A known service cannot use the presenter's address")
        query.windowID = { _ in host.id }
        query.webArea = { child, _, _ in child }
        XCTAssertEqual(try address(), host.id, "A verified same-window WebView forwards through its host")
        query.webArea = { _, _, _ in nil }
        query.actualPID = { _ in host.pid }
        XCTAssertEqual(try address(), host.id)
        query.actualPID = { _ in nil }
        query.hit = { _, _ in nil }
        XCTAssertEqual(try address(), host.id, "A visually addressed window requires no content AX")
    }
}
