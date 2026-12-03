// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import XCTest
@testable import ComputerUseDriver

final class NativeMetricsTests: XCTestCase {
    @MainActor func testBusyReadKeepsItsMetricsInOneHostDiagnosticLine() throws {
        var uptime: TimeInterval = 123_456.789012345
        let metrics = NativeMetrics(clock: { uptime }, retainSpans: true)
        for _ in 0..<2_048 {
            let interval = try XCTUnwrap(metrics.start(.readSubtreePrefetch))
            uptime += 0.000123456789
            interval.end()
        }

        let report = try XCTUnwrap(metrics.finish(method: "inspect", status: "ok"))
        let line = try JSONSerialization.data(withJSONObject: ["requestId": 24, "message": report])
        XCTAssertLessThan(line.count, 65_536)
        let phases = try XCTUnwrap(report["phases"] as? [String: [String: Any]])
        XCTAssertEqual(phases["readSubtreePrefetch"]?["count"] as? Int, 2_048)
        let spans = try XCTUnwrap(report["spans"] as? [[String: Any]])
        let dropped = try XCTUnwrap(report["droppedSpans"] as? Int)
        XCTAssertGreaterThan(spans.count, 0)
        XCTAssertEqual(spans.count + dropped, 2_048)
    }
}
