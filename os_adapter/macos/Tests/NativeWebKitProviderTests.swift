// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeWebKitProviderTests: XCTestCase {
    private typealias Provider = NativeSelectedTextProviderQualification

    private func sample(
        presenter: pid_t = 1, executable: String = "/copy/helper", bundle: String? = "/system",
        identifier: String? = Provider.webContentIdentifier, version: String? = "123",
        signed: () -> Bool = { true }, refreshPID: pid_t = 2, refreshBirth: UInt64 = 10
    ) -> Provider.WebContentIdentity? {
        func process(_ birth: UInt64) -> NativeProcessIdentity {
            NativeProcessIdentity(pid: 2, parent: 1, seconds: birth, microseconds: 0, executable: executable)
        }
        let system = Provider.SystemImplementation(
            bundleIdentifier: Provider.webContentIdentifier, bundlePath: "/system",
            executable: "/system/helper", version: version)
        let facts = Provider.Facts(
            presenterPID: presenter, actualPID: 2, process: process(10), resolvedExecutable: executable,
            runningBundleIdentifier: identifier, runningBundlePath: bundle, system: system)
        return Provider.webContentIdentity(facts, matchesSignedCopy: signed) { (process(refreshBirth), refreshPID) }
    }

    func testFocusedMarkedFieldIsAnEditorRecipeAndTheAddressedFieldRemainsAnObjectEdit() throws {
        let proof = try XCTUnwrap(sample())
        var range = NativeWebKitRangeInsertion.Contract(
            provider: proof, window: 1, role: kAXTextFieldRole, replace: false)
        func channel() -> String? {
            let contract = NativeSelectedTextUnit.Contract(
                role: kAXTextFieldRole, replace: false, geckoProvider: nil, pinnedInsertionSelection: nil,
                webKitRange: range, chromiumRange: nil)
            return NativeInputUnit.selectedText(contract).declaration(
                id: "trial", supported: true, readiness: NativeReadiness())["channel"] as? String
        }
        XCTAssertEqual(channel(), "object")
        range.markedField = AXUIElementCreateApplication(733)
        XCTAssertEqual(channel(), "editor")
    }

    func testSignedCopyExcludesTheEmptySetterWithoutAuthorizingTitlePresses() throws {
        var checks = 0
        let setter = try XCTUnwrap(sample { checks += 1; return true })
        XCTAssertEqual(checks, 1)
        XCTAssertNil(setter.installed)
        XCTAssertThrowsError(try Provider.requireAvailable(setter))
        XCTAssertEqual(setter.diagnostic["executable"] as? String, "/copy/helper")
    }

    func testSignedCopyKeepsRangeEditsLocalToTheNonemptyPlainField() throws {
        let copy = try XCTUnwrap(sample())
        let original = try XCTUnwrap(sample(executable: "/system/helper"))
        let cases: [(String, String?, String, Bool)] = [
            (kAXTextFieldRole, nil, "甲🙂", true), (kAXTextFieldRole, nil, "", false),
            (kAXTextAreaRole, nil, "A", false), (kAXTextFieldRole, "AXSearchField", "A", false),
            (kAXTextFieldRole, kAXSecureTextFieldSubrole, "A", false), (kAXButtonRole, nil, "A", false)
        ]
        for (role, subrole, value, eligible) in cases {
            XCTAssertEqual(NativeWebKitRangeInsertion.permitsRange(
                provider: copy, role: role, subrole: subrole, value: value), eligible)
            XCTAssertTrue(NativeWebKitRangeInsertion.permitsRange(
                provider: original, role: role, subrole: subrole, value: value))
        }
    }

    @MainActor func testColdAddressedWebContentPreparesTheFirstPressIndependentlyOfDOMRole() throws {
        let copy = try XCTUnwrap(sample())
        let original = try XCTUnwrap(sample(executable: "/system/helper"))
        let cases: [(captured: Bool, cold: Bool, needsWindow: Bool, role: String?, eligible: Bool)] = [
            (true, true, false, kAXTextFieldRole, true),
            (false, true, false, kAXTextFieldRole, false),
            (true, false, false, kAXTextFieldRole, false),
            (true, true, true, kAXTextFieldRole, false),
            (true, true, false, kAXButtonRole, true),
            (false, true, false, kAXButtonRole, false),
            (true, false, false, kAXButtonRole, false),
            (true, true, true, kAXButtonRole, false),
            (true, true, false, kAXTextAreaRole, true),
            (true, true, false, kAXCheckBoxRole, true),
            (true, true, false, kAXStaticTextRole, true),
            (true, true, false, kAXGroupRole, true),
            (false, true, false, kAXStaticTextRole, false),
            (true, false, false, kAXCheckBoxRole, false),
            (true, true, true, kAXGroupRole, false),
            (true, true, false, kAXScrollBarRole, false),
            (true, true, false, nil, false)
        ]
        for item in cases {
            let receiver = NativeClickPreparationPipeline.webClickReceiver(
                captured: item.captured, cold: item.cold, needsWindow: item.needsWindow, role: item.role
            ) { includeCopy in
                XCTAssertEqual(includeCopy, item.eligible)
                return includeCopy ? copy : nil
            }
            if item.eligible {
                XCTAssertEqual(receiver?.process, copy.process)
                XCTAssertEqual(receiver?.activity, .optional)
            } else {
                XCTAssertNil(receiver)
            }
            let installed = NativeClickPreparationPipeline.webClickReceiver(
                captured: item.captured, cold: item.cold, needsWindow: item.needsWindow, role: item.role
            ) { _ in original }
            if [kAXTextFieldRole, kAXTextAreaRole, kAXButtonRole].contains(item.role) {
                XCTAssertEqual(installed?.process, original.process)
                XCTAssertNil(installed?.activity, "Keep title preparation local to existing controls")
            } else if item.eligible {
                XCTAssertEqual(installed?.process, original.process)
                XCTAssertEqual(installed?.activity, .optional, "A content point cannot grant title preparation")
            } else {
                XCTAssertNil(installed)
            }
        }
        XCTAssertNil(NativeClickPreparationPipeline.webClickReceiver(
            captured: true, cold: true, needsWindow: false, role: kAXTextFieldRole
        ) { _ in nil })
    }

    @MainActor func testRootHitUsesOnlyTheMarkerOwnerUnderTheOriginalPoint() throws {
        typealias Pipeline = NativeClickPreparationPipeline
        let box = CGRect(x: 603, y: 543, width: 130, height: 54)
        let nearestText = CGRect(x: 745, y: 521, width: 42, height: 20)
        let point = CGPoint(x: 668.5, y: 570.5)
        let rail = CGPoint(x: 854.5, y: 577.5)
        let cases: [(CGPoint, String?, CGRect?, Bool)] = [
            (point, kAXUnknownRole, box, true), (rail, kAXStaticTextRole, nearestText, false),
            (point, kAXScrollBarRole, box, false), (point, "AXWebArea", box, false),
            (point, nil, nil, false), (point, kAXUnknownRole, nil, false)
        ]
        for provider in [try XCTUnwrap(sample()), try XCTUnwrap(sample(executable: "/system/helper"))] {
            for (location, role, frame, expected) in cases {
                let receiver = Pipeline.webClickReceiver(
                    captured: true, cold: true, needsWindow: false, role: "AXWebArea",
                    rootContent: { Pipeline.markerCoversPress(location, role: role, frame: frame) }
                ) { _ in provider }
                XCTAssertEqual(receiver?.process, expected ? provider.process : nil)
                XCTAssertEqual(receiver?.activity, expected ? .optional : nil)
            }
        }
        for (captured, cold, needsWindow, known) in [
            (false, true, false, true), (true, false, false, true),
            (true, true, true, true), (true, true, false, false)
        ] {
            XCTAssertNil(Pipeline.webClickReceiver(
                captured: captured, cold: cold, needsWindow: needsWindow, role: "AXWebArea",
                rootContent: { XCTFail("Only a qualified cold image point needs a marker"); return true }
            ) { _ in known ? self.sample() : nil })
        }
    }

    @MainActor func testASelectedWebRunCanAlreadyReceiveItsFirstPress() throws {
        for provider in [try XCTUnwrap(sample()), try XCTUnwrap(sample(executable: "/system/helper"))] {
            for selected in [true, false] {
                let receiver = NativeClickPreparationPipeline.webClickReceiver(
                    captured: true, cold: true, needsWindow: false, role: kAXStaticTextRole, selected: { selected }
                ) { _ in provider }
                XCTAssertEqual(receiver?.activity, selected ? nil : .optional)
            }
        }
        XCTAssertNil(NativeClickPreparationPipeline.webClickReceiver(
            captured: true, cold: true, needsWindow: false, role: kAXStaticTextRole, selected: {
                XCTFail("Unrelated providers do not need a selection query")
                return false
            }) { _ in nil })
    }

    @MainActor func testWrappedRunSelectionExcludesPointsOnItsUnselectedPrefixAndSuffix() throws {
        typealias Pipeline = NativeClickPreparationPipeline
        var box = CGRect(x: 100, y: 100, width: 120, height: 60)
        let bounds = try XCTUnwrap(AXValueCreate(.cgRect, &box))
        func selected(_ start: Int, _ end: Int, at offset: Int?, y: CGFloat) throws -> Bool {
            var range = CFRange(location: start, length: end - start)
            let raw = try XCTUnwrap(AXValueCreate(.cfRange, &range))
            return Pipeline.pressedSelectedText(
                at: CGPoint(x: 160, y: y), intersection: raw,
                position: { span, rect in
                    XCTAssertEqual(span.location, start)
                    XCTAssertEqual(span.length, end - start)
                    XCTAssertEqual(rect, box)
                    return offset
                }, bounds: { _ in bounds })
        }
        XCTAssertFalse(try selected(9, 23, at: 6, y: 115))
        XCTAssertFalse(try selected(1, 15, at: 18, y: 145))
        XCTAssertTrue(try selected(2, 23, at: 6, y: 115))
        XCTAssertTrue(try selected(1, 22, at: 18, y: 145))
        // The nearest caret can be the right edge of a selected glyph.
        XCTAssertTrue(try selected(1, 18, at: 18, y: 145))
        XCTAssertTrue(try selected(2, 23, at: nil, y: 115))
    }

    @MainActor func testSelectionBypassesColdActivityOnlyWhenThePressIsInsideIt() throws {
        let point = CGPoint(x: 200, y: 100)
        var extent = CFRange(location: 0, length: 7)
        var caret = CFRange(location: 2, length: 0)
        var before = CGRect(x: 110, y: 90, width: 54, height: 20)
        var hit = CGRect(x: 146, y: 90, width: 70, height: 20)
        let selected = try XCTUnwrap(AXValueCreate(.cfRange, &extent))
        let collapsed = try XCTUnwrap(AXValueCreate(.cfRange, &caret))
        let misses = try XCTUnwrap(AXValueCreate(.cgRect, &before))
        let covers = try XCTUnwrap(AXValueCreate(.cgRect, &hit))
        typealias Pipeline = NativeClickPreparationPipeline
        XCTAssertTrue(Pipeline.pressedSelectedText(at: point, intersection: selected) { _ in covers })
        XCTAssertFalse(Pipeline.pressedSelectedText(at: point, intersection: selected) { _ in misses })
        XCTAssertFalse(Pipeline.pressedSelectedText(at: point, intersection: selected) { _ in nil })
        for invalid in [nil, collapsed, covers] {
            XCTAssertFalse(Pipeline.pressedSelectedText(at: point, intersection: invalid) { _ in
                XCTFail("Only a real text intersection needs its bounds")
                return covers
            })
        }
    }

    @MainActor func testMultiParagraphSelectionUsesTheIntersectionAtBothEdges() throws {
        // A paragraph before or after this line makes the document-wide
        // selection bounds cover the point even when only one letter is selected.
        let cases = [(0, 1, 208, 12, false), (7, 1, 264, 13, false),
                     (0, 7, 208, 58, true), (1, 7, 218, 59, true)]
        for (start, length, left, width, expected) in cases {
            var range = CFRange(location: start, length: length)
            let local = try XCTUnwrap(AXValueCreate(.cfRange, &range))
            var frame = CGRect(x: left, y: 550, width: width, height: 20)
            let rectangle = try XCTUnwrap(AXValueCreate(.cgRect, &frame))
            let inside = NativeClickPreparationPipeline.pressedSelectedText(
                at: CGPoint(x: 242.5, y: 560), intersection: local
            ) { argument in
                XCTAssertTrue(CFEqual(argument, local))
                return rectangle
            }
            XCTAssertEqual(inside, expected)
        }
    }

    @MainActor func testOptionalFieldActivityKeepsUnavailablePreparationLocalAndDoesNotRepeatOnWarmClick() async throws {
        let copy = try XCTUnwrap(sample())
        let activity = try XCTUnwrap(NativeClickPreparationPipeline.webClickReceiver(
            captured: true, cold: true, needsWindow: false, role: kAXTextFieldRole
        ) { _ in copy }?.activity)
        var active = false, posts = 0
        func prepare(available: Bool) async throws -> NativeApplicationContextUnit.Outcome {
            try await NativeApplicationContextUnit.prepare(
                pid: 1, requirement: activity, sample: { .init(foregroundPID: 9, reportedActive: active) },
                alreadyPosted: { _ in posts > 0 }, make: { _ in available ? CGEvent(source: nil) : nil },
                post: { _, _ in posts += 1; active = true },
                check: {}, onPreparation: { _ in }, onNativePreparation: { XCTAssertNil($0.window) },
                wait: { _ in XCTFail("No waits for a ready field") })
        }
        let unavailable = try await prepare(available: false)
        XCTAssertEqual(unavailable, .unavailable)
        XCTAssertEqual(posts, 0)
        let first = try await prepare(available: true)
        let next = try await prepare(available: true)
        XCTAssertEqual(first, .activityObserved)
        XCTAssertEqual(next, .skipped)
        XCTAssertEqual(posts, 1)
    }

    func testInstalledProviderKeepsExactProofWithoutExtraSignatureQuery() throws {
        let installed = try XCTUnwrap(sample(executable: "/system/helper", bundle: nil, signed: {
            XCTFail("The established path does not need a copy check")
            return false
        }))
        XCTAssertEqual(installed.installed?.process.pid, 2)
        XCTAssertThrowsError(try Provider.requireAvailable(installed))
    }

    func testSignedIdentityDoesNotRequireRedundantBundleLocationOrBuildNumber() throws {
        let setter = try XCTUnwrap(sample(bundle: nil, version: nil))
        XCTAssertNil(setter.installed)
        XCTAssertThrowsError(try Provider.requireAvailable(setter))
    }

    func testUnknownOrChangedProviderPreservesTheSetter() {
        XCTAssertNil(sample(signed: { false }))
        XCTAssertNil(sample(refreshPID: 3))
        XCTAssertNil(sample(refreshBirth: 11))
        XCTAssertNil(sample(executable: "/system/helper", refreshBirth: 11))
        func unexpected() -> Bool {
            XCTFail("No signature work for unrelated or incomplete providers")
            return true
        }
        XCTAssertNil(sample(presenter: 2, signed: unexpected))
        XCTAssertNil(sample(bundle: nil, signed: { false }))
        XCTAssertNil(sample(bundle: "/different", signed: unexpected))
        XCTAssertNil(sample(identifier: "other", signed: unexpected))
        XCTAssertNoThrow(try Provider.requireAvailable(nil))
    }
}
