// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor
final class NativeWindowNoticeTests: XCTestCase {
    func testOnlyBoundedStaticLabelsMaySupplyNoticeText() {
        let pid = ProcessInfo.processInfo.processIdentifier
        let root = AXUIElementCreateApplication(pid)
        let label = AXUIElementCreateApplication(pid)
        func notice(_ value: String, role: String = kAXStaticTextRole, subrole: String? = nil,
                    flag: String? = nil, owner: pid_t? = nil, count: Int = 1) -> String? {
            NativeWindowNotice.staticText(root, pid: owner ?? pid, children: { _ in
                Array(repeating: label, count: count)
            }, fields: { element in
                var attributes: [String: AXRead<CFTypeRef>] = [
                    kAXRoleAttribute: .value((element === root ? kAXWindowRole : role) as CFString),
                    kAXSubroleAttribute: .unsupported, "AXProtectedContent": .unsupported, "AXHidden": .unsupported
                ]
                if let subrole, element === label { attributes[kAXSubroleAttribute] = .value(subrole as CFString) }
                if let flag { attributes[flag] = .value(kCFBooleanTrue) }
                return attributes
            }, value: { _ in value })
        }
        XCTAssertEqual(notice("  文件已保存\n请查看  "), "文件已保存 请查看")
        XCTAssertEqual(notice("OK", subrole: "AXUnknown"), "OK")
        XCTAssertNil(notice("Other application", owner: pid + 1))
        XCTAssertNil(notice("Secret", flag: "AXProtectedContent"))
        XCTAssertNil(notice("Invisible", flag: "AXHidden"))
        XCTAssertNil(notice("Secret", subrole: kAXSecureTextFieldSubrole))
        XCTAssertEqual(notice("密码不符合要求"), "密码不符合要求")
        XCTAssertNil(notice(String(repeating: "a", count: 257)))
        XCTAssertNil(notice("Too many", count: 4))
        XCTAssertNil(notice("No label", count: 0))
        for role in [kAXMenuRole, kAXTextFieldRole, kAXButtonRole, kAXGroupRole] {
            XCTAssertNil(notice("Not a static notice", role: role))
        }
    }

    func testRejectedWindowsReleaseSlotsAndStillRespectTheInputBudget() {
        var services = NativeWindowNotice.Services()
        var scheduled = [@MainActor () -> Void]()
        services.schedule = { scheduled.append($0) }
        var reads = 0
        services.read = { _, _ in
            reads += 1
            return reads <= 2 ? nil : "Notice \(reads)"
        }
        let notices = NativeWindowNotice(pid: 101, services: services)
        notices.markInput()
        for index in 1...8 {
            notices.created(AXUIElementCreateApplication(pid_t(100 + index)), epoch: UInt64(index))
            scheduled.forEach { $0() }
            scheduled.removeAll()
        }
        XCTAssertEqual(reads, 4)
        XCTAssertEqual(notices.snapshot(through: 8, incarnation: "test"), [
            ["token": "test:3", "text": "Notice 3"], ["token": "test:4", "text": "Notice 4"]
        ])
    }

    func testEventStormDoesNotReadMoreThanTwoWindowsOrRetainRetiredSources() {
        var services = NativeWindowNotice.Services()
        var tasks = [@MainActor () -> Void]()
        services.schedule = { tasks.append($0) }
        var reads = 0
        services.read = { _, _ in
            reads += 1
            return "Received"
        }
        var notices: NativeWindowNotice? = NativeWindowNotice(pid: 123, services: services)
        notices?.markInput()
        for index in 1...8 {
            notices?.created(AXUIElementCreateApplication(pid_t(100 + index)), epoch: UInt64(index))
        }
        XCTAssertEqual(tasks.count, 2)
        XCTAssertEqual(notices?.snapshot(through: 1, incarnation: "sample"),
                       [["token": "sample:1", "text": "Received"]])
        XCTAssertEqual(reads, 1)
        notices = nil
        tasks.forEach { $0() }
        XCTAssertEqual(reads, 1)
    }

    func testWindowCreatedIsReadOutsideCallbackAndBoundToTheOriginalEpoch() async throws {
        let owner = NSRunningApplication.current
        let process = NativeProcessIdentity(pid: owner.processIdentifier, parent: 1,
                                            seconds: 1, microseconds: 0, executable: "/fixture")
        var services = NativeAppObserver.Services()
        services.process = { _ in process }
        services.register = { _, _ in
            .init(observer: nil, notifications: ["AXWindowCreated", "AXLayoutChanged"], stop: {})
        }
        @MainActor final class Clock { var now = 10.0 }
        let clock = Clock()
        var reads = 0
        var tasks = [@MainActor () -> Void]()
        services.notices.clock = { clock.now }
        services.notices.schedule = { tasks.append($0) }
        services.notices.read = { _, pid in
            XCTAssertEqual(pid, process.pid)
            reads += 1
            return "更新完成"
        }
        let observer = NativeAppObserver(services: services, watchTermination: false)
        defer { observer.stop() }
        let start = try XCTUnwrap(observer.status(
            owner: owner, application: "app", session: "session", expected: process).stamp)
        let window = AXUIElementCreateApplication(process.pid)
        func event(_ name: String = "AXWindowCreated") {
            observer.recordEvent(pid: process.pid, incarnation: start.incarnation, name: name, element: window)
        }
        observer.noteForegroundInput(pid: process.pid + 1)
        event()
        XCTAssertTrue(tasks.isEmpty)
        observer.noteForegroundInput(pid: process.pid)
        event("AXLayoutChanged")
        event()
        event()
        XCTAssertEqual(reads, 0)
        XCTAssertEqual(tasks.count, 1)
        tasks.forEach { $0() }
        XCTAssertEqual(reads, 1)
        let update = try await observer.wait(owner: owner, application: "app", session: "session",
                                             after: start.token, timeoutMs: 10)
        let latest = try XCTUnwrap(update.stamp)
        XCTAssertEqual(latest.token, "\(start.incarnation):4")
        XCTAssertEqual(update.events, ["AXLayoutChanged", "AXWindowCreated"])
        XCTAssertTrue(observer.windowNotices(owner: owner, through: start).isEmpty)
        observer.noteForegroundInput(pid: process.pid)
        let expected = [["token": "\(start.incarnation):3", "text": "更新完成"]]
        XCTAssertEqual(observer.windowNotices(owner: owner, through: latest), expected)
        XCTAssertEqual(observer.windowNotices(owner: owner, through: latest), expected)
        clock.now += 2.01
        event()
        XCTAssertEqual(tasks.count, 1)
        XCTAssertTrue(observer.windowNotices(owner: owner, through: latest).isEmpty)
    }
}
