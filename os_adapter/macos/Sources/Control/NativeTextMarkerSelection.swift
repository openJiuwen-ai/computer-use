// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// Provider-owned text positions are opaque. Do not reinterpret them as UTF-16
/// offsets or use displayed text equality to prove a complete selection.
struct NativeTextMarkerSelection {
    static let selectedAttribute = "AXSelectedTextMarkerRange"
    static let startAttribute = "AXStartTextMarker"
    static let endAttribute = "AXEndTextMarker"
    let range: AXTextMarkerRange
    let full: Bool
    var empty: Bool { CFEqual(AXTextMarkerRangeCopyStartMarker(range), AXTextMarkerRangeCopyEndMarker(range)) }

    static func read(whole: () -> AXRead<CFTypeRef>, selected: () -> AXRead<CFTypeRef>, valid: (AXTextMarker) -> Bool)
        -> Self?
    {
        func typed(_ raw: CFTypeRef?) -> AXTextMarkerRange? {
            guard let raw, CFGetTypeID(raw) == AXTextMarkerRangeGetTypeID() else { return nil }
            return unsafeDowncast(raw, to: AXTextMarkerRange.self)
        }
        guard let range = typed(whole().value), valid(AXTextMarkerRangeCopyStartMarker(range)),
            valid(AXTextMarkerRangeCopyEndMarker(range))
        else { return nil }
        let full: Bool
        switch selected() {
        case .value(let raw):
            guard let selection = typed(raw) else { return nil }
            full = CFEqual(range, selection)
        case .unsupported, .unavailable(.noValue): full = false
        default: return nil
        }
        // A changing native extent cannot establish a complete selection.
        guard let after = typed(whole().value), CFEqual(range, after) else { return nil }
        return Self(range: range, full: full)
    }

    static func ownsPosition<Node: Equatable>(_ node: Node, editor: Node, editableAncestor: (Node) -> Node?) -> Bool? {
        node == editor ? true : editableAncestor(node).map { $0 == editor }
    }

    static func selectionOwnership(start: Bool?, end: Bool?) -> Bool? {
        if start == false || end == false { return false }
        return start == true && end == true ? true : nil
    }

    /// Resolve both ends of the current document selection to their editable host.
    @MainActor static func ownership(of editor: AXUIElement, reportedBy observer: AXUIElement? = nil) -> Bool? {
        let source = observer ?? editor
        guard let raw = AXAccess.read(source, selectedAttribute).value,
            CFGetTypeID(raw) == AXTextMarkerRangeGetTypeID() else { return nil }
        let range = unsafeDowncast(raw, to: AXTextMarkerRange.self)
        func owns(_ marker: AXTextMarker) -> Bool? {
            var owner: CFTypeRef?
            guard AXUIElementCopyParameterizedAttributeValue(source, "AXUIElementForTextMarker" as CFString, marker, &owner)
                    == .success, let owner, CFGetTypeID(owner) == AXUIElementGetTypeID() else { return nil }
            let node = unsafeDowncast(owner, to: AXUIElement.self)
            return ownsPosition(node, editor: editor) { AXAccess.element($0, "AXEditableAncestor") }
        }
        let start = AXTextMarkerRangeCopyStartMarker(range), end = AXTextMarkerRangeCopyEndMarker(range)
        let first = owns(start)
        return CFEqual(start, end) ? first : selectionOwnership(start: first, end: owns(end))
    }
}
