// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Final input boundary for an already selected surface. Unlike a read-view
/// selector, this neither picks a modal nor treats the root as the only input
/// surface. Incomplete AX data cannot establish a child relationship.
enum NativeWindowBoundary {
    /// A node read through a parent tree can retain a nearer native sheet.
    /// The caller has matched that original object to the live catalogue.
    /// Only narrow the observed range; a missing, unrelated or outer boundary
    /// never selects a new window. Node-free input supplies no candidate.
    static func interactionWindow(observed: String, candidate: String?, windows: [AppSelection.Window]) -> String {
        guard let candidate else { return observed }
        var current: String? = candidate, seen = Set<String>()
        while let ref = current, seen.insert(ref).inserted {
            if ref == observed { return candidate }
            current = windows.first { $0.ref == ref }?.parent
        }
        return observed
    }

    /// An originally witnessed child is part of the target's input binding.
    /// Check its current attachment without falling back to a different window.
    static func witnessedChild(
        _ child: String, of observed: String, windows: [AppSelection.Window], unknownParents: Set<String>
    ) throws -> String {
        let known = windows.filter { !unknownParents.contains($0.ref) }
        if interactionWindow(observed: observed, candidate: child, windows: known) == child { return child }
        throw DriverError("the observed control window is no longer confirmed within its original scope",
                          code: .inputUnavailable)
    }

    /// A confirmed modal descendant is the current interaction range even
    /// when the public App remains bound to its original document. Prune only
    /// after proving that live relationship; ordinary panels and unknown or
    /// contradictory parent chains keep discovery rooted at the document.
    static func contentRoot<Element>(
        workingRoot: Element, target: Element, same: (Element, Element) -> Bool, modal: (Element) throws -> Bool?,
        parent: (Element) throws -> Element?
    ) rethrows -> Element {
        guard !same(workingRoot, target), try modal(target) == true else { return workingRoot }
        var current = target, seen = [Element]()
        for _ in 0..<32 {
            if same(current, workingRoot) { return target }
            guard !seen.contains(where: { same($0, current) }), let next = try parent(current) else {
                return workingRoot
            }
            seen.append(current)
            current = next
        }
        return workingRoot
    }

    /// Content-discovered surfaces belong to the window whose child edges
    /// expose them. While validating input, only a confirmed ancestor path
    /// ending at this application can exclude another window's contents.
    /// Unknown/recycled/cyclic ancestry keeps the full discovery path.
    static func exploreContents<Element>(
        of window: Element, root: Element, same: (Element, Element) -> Bool, parent: (Element) throws -> Element?,
        isApplication: (Element) throws -> Bool
    ) rethrows -> Bool {
        var node = window, seen = [Element]()
        for _ in 0..<32 {
            if same(node, root) { return true }
            if try isApplication(node) { return false }
            if seen.contains(where: { same($0, node) }) { return true }
            seen.append(node)
            guard let next = try parent(node) else { return true }
            node = next
        }
        return true
    }

    /// Only separately addressed on-screen modal sheets of one document can
    /// establish presentation order. CG's on-screen catalogue is front to back.
    @MainActor static func inputWindows(
        _ windows: [NativeApplicationReader.Window], native: [NativeWindows.Window]
    ) -> [AppSelection.Window] {
        var graph = windows.map { AppSelection.Window(ref: $0.ref, parent: $0.parent, modal: $0.modal == true) }
        let sheets = windows.indices.filter {
            windows[$0].kind == "sheet" && windows[$0].modal == true && !windows[$0].parentUnknown
                && windows[$0].parent != nil
        }
        guard sheets.count > 1 else { return graph }
        for index in sheets {
            guard let id = windows[index].nativeID, windows.filter({ $0.nativeID == id }).count == 1,
                let rank = native.firstIndex(where: { $0.onScreen && $0.mapping.id == id }) else { continue }
            graph[index].presentedSheetOrder = rank
        }
        return graph
    }

    static func blocked(
        root: String, target: String, windows: [AppSelection.Window], focused: @autoclosure () -> String? = nil
    ) throws -> [String] {
        var graph = [String: AppSelection.Window]()
        for window in windows {
            guard graph.updateValue(window, forKey: window.ref) == nil else {
                throw DriverError("native window relationship is ambiguous", code: .inputUnavailable)
            }
        }
        func ancestry(_ ref: String) -> Set<String> {
            var current: String? = ref, seen = Set<String>()
            while let ref = current, seen.insert(ref).inserted { current = graph[ref]?.parent }
            return seen
        }
        let targetPath = ancestry(target)
        guard targetPath.contains(root) else {
            throw DriverError("input surface left its selected working-window range", code: .staleTarget)
        }
        // Nested standalone modal loops can expose two AXModal windows whose
        // AXParent is the application. The current focused modal is operable;
        // the older ownerless modal is not its blocker. This fresh native
        // focus report establishes neither ownership nor keyboard readiness.
        // Ordinary document input needs no additional native focus query.
        let inFocusedModal =
            targetPath.contains { graph[$0]?.modal == true }
            && (focused().map { targetPath.contains($0) && graph[$0]?.modal == true } ?? false)
        return windows.filter { window in
            guard window.modal, !targetPath.contains(window.ref) else { return false }
            // A critical sheet and the sheet it disables can both report the
            // document as AXParent. This relation still applies when a caller
            // originally bound the covered sheet itself as its working root.
            if let rank = window.presentedSheetOrder, let parent = window.parent,
                let selected = targetPath.compactMap({ graph[$0] }).first(where: {
                    $0.parent == parent && $0.presentedSheetOrder != nil
                }), let targetRank = selected.presentedSheetOrder {
                return rank < targetRank
            }
            // A known sheet in this document, or a reported app-modal window
            // without an owner, blocks input. Confirmed child/sibling modals
            // still block even when a stale focus report favors the target.
            // Unknown focus never resolves ambiguous standalone modals.
            return ancestry(window.ref).contains(root)
                || (!inFocusedModal && (window.parent.map { graph[$0] == nil } ?? true))
        }.map(\.ref).sorted()
    }
}
