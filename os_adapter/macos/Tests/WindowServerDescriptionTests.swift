// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

final class WindowServerDescriptionTests: XCTestCase {
    func testReadingOneWindowSamplesOnlyItsCurrentDescriptionAndPreservesConflicts() {
        let number = kCGWindowNumber as String, owner = kCGWindowOwnerPID as String
        var calls = [CGWindowListOption]()
        func sample(_ rows: [[String: Any]]?) -> Int? {
            let result = WindowServerInfo.window(51, describe: { requested in
                XCTAssertEqual(requested, 51)
                return rows
            }) { options, _ in
                calls.append(options)
                return [[number: 51, owner: 97]]
            }
            return result?[owner] as? Int
        }
        XCTAssertEqual(sample([[number: 99], [number: 51, owner: 22]]), 22)
        XCTAssertTrue(calls.isEmpty)
        XCTAssertEqual(sample([[number: 99]]), 97)
        XCTAssertEqual(sample(nil), 97)
        XCTAssertEqual(calls, [.optionIncludingWindow, .optionIncludingWindow])
    }

    func testKnownWindowCanBeDescribedWithoutEnumeratingTheDesktop() {
        let id: CGWindowID = 51
        let number = kCGWindowNumber as String, owner = kCGWindowOwnerPID as String
        var listOptions = [CGWindowListOption]()
        let result = WindowServerInfo.read(id, describe: { requested in
            XCTAssertEqual(requested, id)
            return [[number: 92, owner: 11], [number: 51, owner: 22]]
        }) { options, _ in listOptions.append(options); return [] }
        guard case .present(let row) = result else { return XCTFail("exact window was dropped") }
        XCTAssertEqual(row[owner] as? Int, 22)
        XCTAssertEqual(listOptions, [.optionIncludingWindow])
    }

    func testDirectOwnerRemainsAuthoritativeAndUnknownDescriptionPreservesCatalogueFallback() {
        let number = kCGWindowNumber as String, owner = kCGWindowOwnerPID as String
        let direct = WindowServerInfo.read(51, describe: { _ in XCTFail("direct owner was replaced"); return nil }) {
            _, _ in [[number: 51, owner: 97]]
        }
        guard case .present(let row) = direct else { return XCTFail("missing direct record") }
        XCTAssertEqual(row[owner] as? Int, 97)
        var calls = [CGWindowListOption]()
        let unknown = WindowServerInfo.read(51, describe: { _ in [[number: 92]] }) { options, _ in
            calls.append(options)
            return nil
        }
        guard case .unavailable = unknown else { return XCTFail("lookup failure was recorded as absence") }
        XCTAssertEqual(calls, [.optionIncludingWindow, .optionAll])
    }
}
