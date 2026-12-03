// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativePageScrollTests: XCTestCase {
    @MainActor private final class Provider {
        let row = AXUIElementCreateApplication(11001)
        let region = AXUIElementCreateApplication(11002)
        let bar = AXUIElementCreateApplication(11003)
        let button = AXUIElementCreateApplication(11004)
        let replacement = AXUIElementCreateApplication(11005)
        var rowPresent = true
        var rowReads = 0
        var currentBar: AXUIElement?
        var currentButton: AXUIElement?
        var expired: AXUIElement?
        var expireOriginalWithAuxiliary = false
        var attempted: [AXUIElement] = []
        var nextPress: (Int) -> AXError = { _ in .success }

        func makeUnit(addressingBar: Bool = false) -> NativeScrollUnit {
            var queries = NativeScrollUnit.Queries()
            queries.read = { element, key in
                if self.expired.map({ CFEqual($0, element) }) == true {
                    if self.expireOriginalWithAuxiliary { self.rowPresent = false }
                    return .invalid
                }
                if CFEqual(element, self.row) {
                    self.rowReads += 1
                    guard self.rowPresent else { return .invalid }
                    if key == kAXRoleAttribute { return .value(kAXRowRole as CFString) }
                    if key == kAXParentAttribute { return .value(self.region) }
                } else if CFEqual(element, self.region) {
                    if key == kAXRoleAttribute { return .value(kAXScrollAreaRole as CFString) }
                    if key == kAXVerticalScrollBarAttribute { return .value(self.currentBar ?? self.bar) }
                } else if CFEqual(element, self.bar) {
                    if key == kAXRoleAttribute { return .value(kAXScrollBarRole as CFString) }
                    if key == kAXOrientationAttribute { return .value(kAXVerticalOrientationValue as CFString) }
                    if key == kAXParentAttribute { return .value(self.region) }
                } else if CFEqual(element, self.button) {
                    if key == kAXRoleAttribute { return .value(kAXButtonRole as CFString) }
                    if key == kAXSubroleAttribute { return .value(kAXIncrementPageSubrole as CFString) }
                    if key == kAXParentAttribute { return .value(self.bar) }
                }
                return .unsupported
            }
            queries.pageBarChildren = { bar in
                XCTAssertTrue(CFEqual(bar, self.bar))
                return [self.currentButton ?? self.button]
            }
            queries.actions = { button in
                XCTAssertTrue(CFEqual(button, self.button))
                return [kAXPressAction]
            }
            queries.press = { button in
                self.attempted.append(button)
                self.rowPresent = false // The provider recycles the now-offscreen content row.
                return self.nextPress(self.attempted.count)
            }
            return NativeScrollUnit(
                requested: addressingBar ? bar : row, region: addressingBar ? bar : region,
                bar: bar, button: button, queries: queries)
        }
    }

    @MainActor private func pages() throws -> NativeScrollIntent {
        try NativeScrollIntent(
            unit: "native_scroll", kind: "scroll", parameters: ["direction": "down", "pages": 3], foreground: false)
    }

    @MainActor private func run(
        _ provider: Provider, check: () throws -> Void = {}, checkContinuation: () throws -> Void = {}
    ) async throws -> NativeExecutionReceipt {
        let request = try pages(), receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        do {
            try await provider.makeUnit().perform(
                request, check: check, checkContinuation: checkContinuation,
                onDispatch: { receipt.dispatch = "unknown" }, onAccepted: receipt.recordAccepted)
            receipt.dispatch = "dispatched"
        } catch {
            receipt.recordFailure(error)
        }
        return receipt
    }

    @MainActor func testScrollsAllPagesAfterFirstPageRecyclesTheOriginalContentRow() async throws {
        let provider = Provider()
        var originalChecks = [Int](), continuationChecks = [Int]()
        let receipt = try await run(provider, check: { originalChecks.append(provider.attempted.count) },
            checkContinuation: { continuationChecks.append(provider.attempted.count) })
        XCTAssertEqual(originalChecks, [0])
        XCTAssertEqual(continuationChecks, [1, 2])
        XCTAssertEqual(provider.rowReads, 2)
        XCTAssertEqual(receipt.dispatch, "dispatched")
        XCTAssertEqual(receipt.acceptedCount, 3)
        XCTAssertFalse(provider.rowPresent)
        XCTAssertEqual(provider.attempted.count, 3)
        XCTAssertTrue(provider.attempted.allSatisfy { CFEqual($0, provider.button) })
    }

    @MainActor func testExpiredOriginalContentStillStopsTheFirstPage() async throws {
        let provider = Provider()
        provider.rowPresent = false
        let receipt = try await run(provider, checkContinuation: { XCTFail("no page was accepted") })
        XCTAssertEqual(receipt.errorCode, .staleTarget)
        XCTAssertEqual(receipt.dispatch, "notDispatched")
        XCTAssertTrue(provider.attempted.isEmpty)
    }

    @MainActor func testReplacedBarOrButtonStopsRemainingPages() async throws {
        for replaceBar in [true, false] {
            let provider = Provider()
            let receipt = try await run(provider, checkContinuation: {
                if replaceBar { provider.currentBar = provider.replacement }
                else { provider.currentButton = provider.replacement }
            })
            XCTAssertEqual(receipt.errorCode, .inputUnavailable)
            XCTAssertEqual(receipt.dispatch, "partial")
            XCTAssertEqual(receipt.acceptedCount, 1)
            XCTAssertEqual(provider.attempted.count, 1)
            XCTAssertTrue(provider.attempted.allSatisfy { CFEqual($0, provider.button) })
        }
    }

    @MainActor func testExpiredAuxiliaryProxyOnlyWithdrawsTheUnstartedPageRoute() async throws {
        for expiresBar in [true, false] {
            let provider = Provider()
            let auxiliary = expiresBar ? provider.bar : provider.button
            provider.expired = auxiliary
            XCTAssertThrowsError(try provider.makeUnit().validate()) { error in
                XCTAssertTrue(error is NativeRouteUnavailable, "\(error)")
            }
            let beforeInput = try await run(provider)
            XCTAssertEqual(beforeInput.errorCode, .inputUnavailable)
            XCTAssertEqual(beforeInput.dispatch, "notDispatched")
            XCTAssertTrue(provider.attempted.isEmpty)

            provider.expired = nil
            let afterPage = try await run(provider, checkContinuation: { provider.expired = auxiliary })
            XCTAssertEqual(afterPage.errorCode, .staleTarget)
            XCTAssertEqual(afterPage.dispatch, "partial")
            XCTAssertEqual(afterPage.acceptedCount, 1)
            XCTAssertEqual(provider.attempted.count, 1)
        }
    }

    @MainActor func testOriginalExpiryCannotQualifyAuxiliaryFallback() {
        let provider = Provider()
        provider.expired = provider.bar
        XCTAssertThrowsError(try provider.makeUnit(addressingBar: true).validate()) { error in
            XCTAssertFalse(error is NativeRouteUnavailable)
            XCTAssertEqual((error as? ClassifiedFailure)?.code, .staleTarget)
        }

        provider.expireOriginalWithAuxiliary = true
        XCTAssertThrowsError(try provider.makeUnit().validate()) { error in
            XCTAssertFalse(error is NativeRouteUnavailable)
            XCTAssertEqual((error as? ClassifiedFailure)?.code, .staleTarget)
        }
    }

    @MainActor func testLiveViewportCanUseAnotherRouteWhenThePageControlWasReplaced() {
        for replaceBar in [false, true] {
            let provider = Provider()
            if replaceBar { provider.currentBar = provider.replacement }
            else { provider.currentButton = provider.replacement }
            XCTAssertThrowsError(try provider.makeUnit().validate()) { error in
                XCTAssertTrue(error is NativeRouteUnavailable, "the viewport still exists: \(error)")
            }
            XCTAssertTrue(provider.attempted.isEmpty)
        }
    }

    @MainActor func testModalScopeChangeStopsTheNextPage() async throws {
        let provider = Provider()
        let receipt = try await run(provider, checkContinuation: {
            throw DriverError("scroll target is blocked by a modal", code: .blockedByModal)
        })
        XCTAssertEqual(receipt.errorCode, .blockedByModal)
        XCTAssertEqual(receipt.dispatch, "partial")
        XCTAssertEqual(receipt.acceptedCount, 1)
        XCTAssertEqual(provider.attempted.count, 1)
    }

    @MainActor func testUncertainSecondPageRetainsAcceptedPrefixWithoutRetryOrThirdPage() async throws {
        let provider = Provider()
        provider.nextPress = { $0 == 2 ? .cannotComplete : .success }
        let receipt = try await run(provider)
        XCTAssertEqual(receipt.errorCode, .executionUnknown)
        XCTAssertEqual(receipt.dispatch, "partial")
        XCTAssertEqual(receipt.acceptedCount, 1)
        XCTAssertNil(receipt.retryReason)
        XCTAssertEqual(provider.attempted.count, 2)
        XCTAssertTrue(provider.attempted.allSatisfy { CFEqual($0, provider.button) })
    }
}
