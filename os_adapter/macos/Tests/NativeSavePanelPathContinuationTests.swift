// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeSavePanelPathContinuationTests: XCTestCase {
    func testPathContinuesOnlyInTheNewOriginalSheetRegardlessOfAccessoryCount() throws {
        let host = NativeProcessIdentity(pid: 901, parent: 1, seconds: 2, microseconds: 0, executable: "host")
        let service = NativeProcessIdentity(pid: 902, parent: 1, seconds: 3, microseconds: 0, executable: "service")
        let nodes = (1000..<1030).map { AXUIElementCreateApplication(pid_t($0)) }
        let panel = nodes[0], group = nodes[1], name = nodes[2], sheet = nodes[3], field = nodes[4], otherSheet = nodes[5]
        let accessories = Array(nodes.dropFirst(6))
        let windows: [AXUIElement: CGWindowID] = [panel: 10, group: 20, name: 20, sheet: 11, field: 21]
        let mapping = WindowGeometry.WindowMapping(id: 10, pid: host.pid, frame: .zero, title: nil, width: 20, height: 20)
        let recipient = NativeKeyboardRecipient(pid: service.pid, window: 20, remoteElement: name, presenter: host.pid,
            process: service, axWindow: 20, remoteRoute: .viewService(.init(window: mapping, process: host)),
            endpoint: .init(element: name, pid: service.pid, kind: .prohibitedApplication), endpointProcess: service)
        var state = NativeReceiverSnapshot(windowRoute: "yes", focus: name, ancestors: [], foreground: true,
            window: panel, scopeRoute: "yes", rawFocus: name, rawFocusOwner: panel, rawLocalFocus: true)
        var focus = name, sheets = [AXUIElement]()
        var access = NativeSavePanelPathContinuation.Access()
        access.publicPID = { _ in host.pid }
        access.owner = { [10, 11].contains($0) ? host.pid : service.pid }
        access.parents = { _ in [11: 10, 21: 20] }
        access.ownedWindows = { _ in [10, 20] }
        access.receiver.windowID = { windows[$0] }
        access.receiver.actualPID = { [panel, sheet].contains($0) ? host.pid : service.pid }
        access.receiver.focusReport = { _ in .element(focus) }
        access.receiver.process = { $0 == host.pid ? host : service }
        access.receiver.endpoint = { .init(element: $0, pid: service.pid, kind: .prohibitedApplication) }
        access.read = { node, key in
            switch key {
            case kAXRoleAttribute:
                let roles = [panel: kAXWindowRole, group: kAXSplitGroupRole, name: kAXTextFieldRole, sheet: kAXSheetRole,
                             field: kAXTextFieldRole, otherSheet: kAXSheetRole]
                return .value((roles[node] ?? kAXStaticTextRole) as CFString)
            case kAXSubroleAttribute: return .value(kAXDialogSubrole as CFString)
            case kAXIdentifierAttribute:
                let ids = [panel: "save-panel", name: "saveAsNameTextField", sheet: "GoToWindow", field: "PathTextField"]
                return ids[node].map { .value($0 as CFString) } ?? .unsupported
            case kAXValueAttribute: return .value((node == field ? "/" : "") as CFString)
            case kAXSelectedTextRangeAttribute:
                var range = CFRange(location: node == field ? 1 : 0, length: 0)
                return .value(AXValueCreate(.cfRange, &range)!)
            case kAXModalAttribute, kAXEnabledAttribute: return .value(kCFBooleanTrue)
            case kAXFocusedAttribute: return .value(node == focus ? kCFBooleanTrue : kCFBooleanFalse)
            case kAXParentAttribute:
                return [name: group, group: panel, sheet: panel, field: sheet][node].map { .value($0) } ?? .unsupported
            case kAXChildrenAttribute:
                if node == panel { return .value((accessories + [group] + sheets) as CFArray) }
                if node == group { return .value((accessories + [name]) as CFArray) }
                if node == sheet { return .value((accessories + [field]) as CFArray) }
                return .value([] as CFArray)
            default: return .unsupported
            }
        }
        let path = try XCTUnwrap(NativeSavePanelPathContinuation.capture(
            window: panel, element: name, text: "/folder", state: state, delivery: .process(recipient), access: access))
        focus = field
        state.rawFocus = field
        sheets = [sheet]
        let proof = try XCTUnwrap(path.resolve(postedPrefix: "/", state: state))
        XCTAssertEqual(proof.recipient.remoteElement, field)
        sheets.append(otherSheet)
        XCTAssertNil(try path.resolve(postedPrefix: "/f", state: state))
    }
}
