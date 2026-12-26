// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

@MainActor final class ForegroundTimingTests: XCTestCase {
    func testFastGlobalTextKeepsEveryScalarAndAValidationBoundary() async throws {
        var result = ""
        try await Input.sendTextPairs("ABC中文🌱", separation: 0) { scalar, notBefore in
            XCTAssertEqual(notBefore == nil, result.isEmpty)
            result.unicodeScalars.append(scalar)
        }
        XCTAssertEqual(result, "ABC中文🌱")
    }

    func testGlobalKeyboardDoesNotChargeOneTimerPerCharacterOrShortenClipboardHandoff() async throws {
        var waits = [Duration]()
        try await Input.waitForScalarRelease(fastText: true) { waits.append($0) }
        XCTAssertTrue(waits.isEmpty)
        waits.removeAll()
        try await Input.waitForScalarRelease(fastText: false) { waits.append($0) }
        XCTAssertEqual(waits, [.milliseconds(10)])
        XCTAssertFalse(Input.promptGlobalDelivery(.desktop, text: false, preparing: false))
        NativeInputAuthorization.$globalInputRequested.withValue(true) {
            XCTAssertTrue(Input.promptGlobalDelivery(.desktop, text: false, preparing: false))
            XCTAssertTrue(Input.promptGlobalDelivery(.desktop, text: true, preparing: false))
            XCTAssertFalse(Input.promptGlobalDelivery(.desktop, text: false, preparing: true))
        }
    }

    func testExplicitGlobalSingleClickRetainsTwoMovesAndPairedRelease() async throws {
        func schedule(_ global: Bool, count: Int = 1) throws -> NativePointerEvents {
            let request = try NativePointerIntent(unit: "pointer_sequence", kind: "click",
                parameters: ["x": 100, "y": 100, "count": count, "button": "left"], foreground: false, screen: true)
            return try NativeInputAuthorization.$globalInputRequested.withValue(global) {
                try NativePointerEvents(request: request, from: .init(x: 100, y: 100), to: nil,
                    viewport: .init(width: 640, height: 480), source: Input.source())
            }
        }
        let quick = try schedule(true)
        XCTAssertEqual(quick.items.compactMap { $0.event?.type }, [.mouseMoved, .mouseMoved, .leftMouseDown])
        XCTAssertEqual(quick.items.compactMap { $0.release?.type }, [.leftMouseUp])
        XCTAssertLessThanOrEqual(quick.items.map(\.delayMs).reduce(0, +), 6)
        XCTAssertTrue(quick.items.suffix(3).allSatisfy { $0.delayMs > 0 })
        XCTAssertEqual(try schedule(false).items.map(\.delayMs).reduce(0, +), 55)
        XCTAssertEqual(try schedule(true, count: 2).items.map(\.delayMs), try schedule(false, count: 2).items.map(\.delayMs))
    }
}
