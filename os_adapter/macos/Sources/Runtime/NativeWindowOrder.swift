// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

/// Optional effect-boundary diagnostics. Snapshots are front-to-back and only
/// compare regular windows with the original foreground application's top window.
@MainActor struct NativeWindowOrder {
    struct Window: Equatable {
        let id: CGWindowID
        let pid: pid_t
        let frame: CGRect
    }

    private let baseline: [Window]?
    private let reference: Window?
    private var targets = [CGWindowID: pid_t]()
    private var raised = Set<CGWindowID>()
    private var incomplete = false
    private var processSampling = false
    private var processTargets = [CGWindowID: pid_t]()
    private var processRaised = Set<CGWindowID>()
    private var processIncomplete = false

    init(baseline: [Window]?, foreground: pid_t?) {
        self.baseline = baseline
        reference = baseline?.first { $0.pid == foreground }
    }

    mutating func track(window id: CGWindowID?, owner expectedOwner: pid_t?, current: [Window]?) {
        guard let id, id != kCGNullWindowID else {
            incomplete = true
            return
        }
        // WindowServer selection sometimes supplies only its window number.
        // Borrow owners from the same order samples, never a sibling of the PID.
        let owners = [expectedOwner, targets[id], baseline?.first { $0.id == id }?.pid,
                      current?.first { $0.id == id }?.pid].compactMap { $0 }
        guard let owner = owners.first, owners.allSatisfy({ $0 == owner }) else {
            incomplete = true
            return
        }
        if id != reference?.id { targets[id] = owner }
    }

    /// A process-wide notification can raise one of its existing ordinary
    /// windows without addressing it. Exclude windows already ahead of the
    /// original foreground at either starting boundary.
    mutating func trackProcess(_ pid: pid_t?, current: [Window]?) {
        processSampling = true
        guard let pid, pid > 0, let reference, let baseline, let current else {
            processIncomplete = true
            return
        }
        let candidates = Dictionary(
            baseline.filter { $0.pid == pid && $0.id != reference.id }.map { ($0.id, pid) },
            uniquingKeysWith: { first, _ in first })
        guard !candidates.isEmpty,
            let atStart = Self.above(reference: reference, in: baseline, targets: candidates, overlappingOnly: false),
            let before = Self.above(reference: reference, in: current, targets: candidates, overlappingOnly: false)
        else {
            processIncomplete = true
            return
        }
        let present = Set(current.compactMap { candidates[$0.id] == $0.pid ? $0.id : nil })
        processIncomplete = processIncomplete || present.count != candidates.count
        for id in present.subtracting(atStart).subtracting(before) {
            processTargets[id] = pid
        }
    }

    mutating func observe(_ windows: [Window]?) {
        if !targets.isEmpty {
            let sample = crossings(for: targets, in: windows)
            incomplete = incomplete || !sample.complete
            raised.formUnion(sample.raised)
        }
        if !processTargets.isEmpty {
            let sample = crossings(for: processTargets, in: windows)
            processIncomplete = processIncomplete || !sample.complete
            processRaised.formUnion(sample.raised)
        }
    }

    private func crossings(
        for targets: [CGWindowID: pid_t], in windows: [Window]?
    ) -> (raised: Set<CGWindowID>, complete: Bool) {
        guard let reference, let baseline, let windows,
            let initiallyAbove = Self.above(reference: reference, in: baseline, targets: targets),
            let currentlyAbove = Self.above(reference: reference, in: windows, targets: targets)
        else { return ([], false) }
        let visible = Set(windows.compactMap { targets[$0.id] == $0.pid ? $0.id : nil })
        return (currentlyAbove.subtracting(initiallyAbove), visible.count == targets.count)
    }

    var diagnostics: [String: Any] {
        let state = !raised.isEmpty ? "yes" : incomplete || targets.isEmpty ? "unknown" : "no"
        var result: [String: Any] = [
            "targetWindowRaisedOverForeground": state,
            "windowOrderSampling": "effectBoundaries",
            "newlyOverlappingWindowIDs": raised.sorted(),
        ]
        if processSampling {
            result["processWindowRaisedOverForeground"] =
                !processRaised.isEmpty ? "yes" : processIncomplete ? "unknown" : "no"
            result["newlyOverlappingProcessWindowIDs"] = processRaised.sorted()
        }
        if let reference { result["windowOrderReferenceID"] = reference.id }
        return result
    }

    private static func above(
        reference: Window, in windows: [Window], targets: [CGWindowID: pid_t], overlappingOnly: Bool = true
    ) -> Set<CGWindowID>? {
        guard let index = windows.firstIndex(where: { $0.id == reference.id && $0.pid == reference.pid }) else {
            return nil
        }
        return Set(windows.prefix(upTo: index).compactMap { window in
            targets[window.id] == window.pid && (!overlappingOnly || windows[index].frame.intersects(window.frame))
                ? window.id : nil
        })
    }

    /// An ordinary window can move ahead of another application's windows
    /// while staying below the foreground. Compare only stable foreign rows
    /// so a sibling appearing or a foreign window moving cannot masquerade
    /// as a crossing by the original window.
    static func foreignWindowsPassed(
        by target: Window, from before: [Window], to after: [Window]?
    ) -> [Window]? {
        guard let after, let start = before.firstIndex(of: target), let end = after.firstIndex(of: target) else {
            return nil
        }
        let foreign = before.filter { $0.pid != target.pid }
        guard foreign == after.filter({ $0.pid != target.pid }) else { return nil }
        let originalCount = before[..<start].count { $0.pid != target.pid }
        let currentCount = after[..<end].count { $0.pid != target.pid }
        guard currentCount <= originalCount else { return nil }
        return Array(foreign[currentCount..<originalCount])
    }

    struct RaiseObservation {
        let owner: pid_t
        let original: CGWindowID?
        let frontOwner: pid_t?
        let focused: CGWindowID?
        let sameFocusedObject: Bool
        let windows: [Window]?

        /// An identical AX proxy can contribute its independently mapped native
        /// number. A different focused object cannot supply a missing target ID.
        var originalID: CGWindowID? { original ?? (sameFocusedObject ? focused : nil) }
        var rank: Int? { windows?.firstIndex(where: { $0.pid == owner && $0.id == originalID }) }

        var refusal: String? {
            guard frontOwner == owner else { return "the original application's process is not frontmost" }
            guard let originalID, originalID != kCGNullWindowID else { return "the original AX window has no verified native number" }
            if sameFocusedObject, let focused, originalID != focused {
                return "the original AX window and its focused proxy have conflicting native numbers"
            }
            guard let windows, let rank else { return "the original window is absent from the on-screen window order" }
            if rank == 0 { return nil }
            guard focused == originalID || sameFocusedObject else {
                return "the original is neither first in the window order nor the user's focused window"
            }
            let frame = windows[rank].frame
            if let blocker = windows[..<rank].first(where: {
                let intersection = frame.intersection($0.frame)
                return !intersection.isNull && !intersection.isEmpty
            }) {
                return "window \(blocker.id) of process \(blocker.pid) is above and overlaps the original window"
            }
            return nil
        }
    }

    static func snapshot() -> [Window]? {
        let options: CGWindowListOption = [.optionOnScreenOnly, .excludeDesktopElements]
        guard let rows = CGWindowListCopyWindowInfo(options, kCGNullWindowID) as? [[String: Any]] else { return nil }
        return regularWindows(in: rows)
    }

    static func regularWindows(
        in rows: [[String: Any]], isDecoration: @MainActor ([String: Any]) -> Bool = NativeDesktopDecoration.isDecoration
    ) -> [Window] {
        rows.compactMap { row in
            guard row[kCGWindowLayer as String] as? Int == 0,
                let id = row[kCGWindowNumber as String] as? CGWindowID,
                let pid = row[kCGWindowOwnerPID as String] as? pid_t,
                let bounds = row[kCGWindowBounds as String] as? NSDictionary,
                let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary), !frame.isEmpty,
                // The agent pointer is a transparent marker spanning the target window.
                // Other panels, including this driver's interactive ones, still participate.
                !isDecoration(row)
            else { return nil }
            return Window(id: id, pid: pid, frame: frame)
        }
    }
}
