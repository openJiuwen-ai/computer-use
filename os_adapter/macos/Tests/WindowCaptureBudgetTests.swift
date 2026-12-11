// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import ImageIO
import os
import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

final class WindowCaptureBudgetTests: XCTestCase {
    @MainActor func testAdmittedWindowPixelsCanBeEncodedInTheFinalizationReserve() async throws {
        let clock = OSAllocatedUnfairLock(initialState: 0.0)
        let budget = ObservationBudget(deadline: 10, startedAt: 0, clock: { clock.withLock { $0 } })
        let canvas = try XCTUnwrap(CGContext(
            data: nil, width: 2, height: 3, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        canvas.setFillColor(red: 1, green: 0, blue: 0, alpha: 1)
        canvas.fill(CGRect(x: 0, y: 0, width: 2, height: 3))
        let pixels = try XCTUnwrap(canvas.makeImage())
        let (prepared, preparation) = AsyncStream<Void>.makeStream()

        let encoded = try await RequestDiagnostics.$observationBudget.withValue(budget) {
            let admitted = try await WindowCaptureJoin.run(check: {}, include: {
                preparation.yield(())
                preparation.finish()
            }, pixels: {
                for await _ in prepared { break }
                clock.withLock { $0 = 9.75 }
                return pixels
            })
            XCTAssertFalse(budget.canCollect())
            return try CapturedImage.encodePNG(admitted)
        }
        let data = try XCTUnwrap(Data(base64Encoded: encoded))
        let source = try XCTUnwrap(CGImageSourceCreateWithData(data as CFData, nil))
        let decoded = try XCTUnwrap(CGImageSourceCreateImageAtIndex(source, 0, nil))
        XCTAssertEqual(decoded.width, 2)
        XCTAssertEqual(decoded.height, 3)
    }

    @MainActor func testExpiredCollectionBudgetDoesNotStartEitherWindowCaptureBranch() async throws {
        let budget = ObservationBudget(deadline: 10, startedAt: 0, clock: { 9.75 })
        do {
            let _: Int = try await RequestDiagnostics.$observationBudget.withValue(budget) {
                try await WindowCaptureJoin.run(check: {}, include: {
                    XCTFail("sharing must not start after the collection cutoff")
                }, pixels: {
                    XCTFail("pixel capture must not start after the collection cutoff")
                    return 1
                })
            }
            XCTFail("an unadmitted attempt cannot publish pixels")
        } catch is ObservationBudgetExceeded {}
    }

    @MainActor func testReservePreservesConfirmedWindowLossOrRefusalAndPreventsRetry() async throws {
        let clock = OSAllocatedUnfairLock(initialState: 0.0)
        let budget = ObservationBudget(deadline: 10, startedAt: 0, clock: { clock.withLock { $0 } })
        let lost = ObservationChanged("the original window disappeared")
        let denied = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        let transient = WindowCapturePending(description: "the window catalogue is updating")
        let errors: [Error] = [lost, denied, transient]
        for failure in errors {
            clock.withLock { $0 = 0 }
            var attempts = 0
            do {
                let _: Int = try await RequestDiagnostics.$observationBudget.withValue(budget) {
                    try await WindowCaptureRetry.run(
                        maximumAttempts: 2, check: RequestDiagnostics.checkObservationBudget,
                        validateOriginalScope: { XCTFail("new collection requires collection budget") },
                        permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
                    ) {
                        attempts += 1
                        clock.withLock { $0 = 9.75 }
                        throw failure
                    }
                }
                XCTFail("a failed image attempt cannot publish pixels")
            } catch {
                if failure is ObservationChanged {
                    XCTAssertEqual((error as? ClassifiedFailure)?.code, .staleTarget)
                    XCTAssertEqual(String(describing: error), String(describing: lost))
                } else if failure is WindowCapturePending {
                    XCTAssertTrue(error is ObservationBudgetExceeded)
                } else {
                    XCTAssertEqual((error as? WindowCaptureRefused)?.description, denied.localizedDescription)
                }
            }
            XCTAssertEqual(attempts, 1)
        }
    }
}

extension WindowCaptureBudgetTests {
    @MainActor func testMissingCatalogueCallbackStopsWithoutWaitingForLateSystemReply() async {
        let (lateReply, reply) = AsyncStream<Int>.makeStream()
        var published = false
        let start = ProcessInfo.processInfo.systemUptime
        do {
            let _: Int = try await WindowCaptureRetry.selecting(until: start + 0.05) { selected in
                for await _ in lateReply { break }
                try RequestDiagnostics.checkObservationBudget()
                selected()
                published = true
                return 1
            }
            XCTFail("A missing catalogue callback cannot deliver pixels")
        } catch {
            XCTAssertEqual((error as? ClassifiedFailure)?.code, .observationIncomplete)
        }
        XCTAssertLessThan(ProcessInfo.processInfo.systemUptime - start, 1)
        reply.yield(1)
        reply.finish()
        await Task.yield()
        XCTAssertFalse(published)
    }

    @MainActor func testAdmittedPixelsCanFinishAfterTheCatalogueDeadline() async throws {
        let result = try await WindowCaptureRetry.selecting(until: ProcessInfo.processInfo.systemUptime + 0.05) { selected in
            selected()
            try await Task.sleep(for: .milliseconds(80))
            return 42
        }
        XCTAssertEqual(result, 42)
    }

    @MainActor func testStableMissingWindowStopsAtOneSecondButChangedGeometryCanRecover() async throws {
        for moving in [false, true] {
            var now = 0.0, attempts = 0
            do {
                let result = try await WindowCaptureRetry.run(
                    maximumAttempts: 12, check: {}, validateOriginalScope: {},
                    permits: { $0 is WindowCapturePending }, clock: { now }
                ) {
                    attempts += 1
                    now += 0.25
                    XCTAssertEqual(WindowCaptureRetry.catalogueDeadline == nil, attempts == 1)
                    if attempts == 8 { return 42 }
                    let expected = CGRect(x: 0, y: 0, width: 100, height: 100)
                    let candidate = expected.offsetBy(dx: CGFloat(5 - attempts / 3), dy: 0)
                    let evidence: WindowCapturePending.Catalogue = moving && attempts >= 3
                        ? .geometryMismatch(expected: expected, candidate: candidate) : .missingCandidate
                    throw WindowCapturePending(description: "unavailable", catalogue: evidence)
                }
                XCTAssertTrue(moving)
                XCTAssertEqual(result, 42)
            } catch let error as WindowCapturePending {
                XCTAssertFalse(moving)
                XCTAssertEqual(error.description, "unavailable")
                XCTAssertEqual(now, 1)
            }
        }
    }
}
