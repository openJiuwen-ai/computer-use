// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import CoreGraphics

/// PURE: pinned Chromium Cocoa positive evidence for one addressed whole-value
/// replacement. Missing evidence only removes this new offer, never an old
/// property or keyboard offer. No app name, DOM id, URL or current text enters
/// the returned equality contract.
enum NativeProviderTextValueEvidence {
    /// A refreshed AXWindow proxy may denote the same fixed WindowServer
    /// lifetime. No title, geometry or non-window ancestor substitutes for it.
    static func reachesFixedWindow(
        sameProxy: Bool, role: String, owner: Int32?, presenter: Int32,
        currentID: UInt32?, expectedID: UInt32
    ) -> Bool {
        owner == presenter && expectedID != 0 && role == "AXWindow"
            && (sameProxy || currentID == expectedID)
    }
    enum OptionalAttribute<Value: Equatable>: Equatable { case value(Value), absent, unknown }
    enum Bounds: Equatable {
        case rectangle(CGRect)
        case unavailable(Int32)
        case malformed
    }
    enum FieldKind: String {
        case singleLine = "AXTextField"
        case multiline = "AXTextArea"
    }
    struct ScopeFacts {
        var presenterPID: Int32
        var elementPublicPID: Int32?
        var elementActualPID: Int32?
        var windowPublicPID: Int32?
        var webAreaPublicPID: Int32?
        var webAreaActualPID: Int32?
        var originalWindowID: UInt32?
        var elementWindowID: UInt32?
        var webAreaWindowID: UInt32?
        var reachedOriginalWindow: Bool
        var exactlyOneWebArea: Bool
        var elementProviderNodeID: String?
        var webAreaProviderNodeID: String?
    }
    struct Facts {
        var role: String?
        var subrole: OptionalAttribute<String>
        var valueWritable: Bool?
        var enabled: Bool?
        var editable: OptionalAttribute<Bool>
        var valueUTF16Length: Int?
        var rangeLocation: Int
        var rangeLength: Int
        var bounds: Bounds
        var scope: ScopeFacts
        var nativeTextNode: Int32? = nil
    }
    struct Proof: Equatable {
        let presenterPID: Int32
        let windowID: UInt32
        let elementProviderNodeID: Int32
        let webAreaProviderNodeID: Int32
        let fieldKind: FieldKind
        fileprivate init(
            presenterPID: Int32, windowID: UInt32, element: Int32, webArea: Int32, fieldKind: FieldKind
        ) {
            self.presenterPID = presenterPID
            self.windowID = windowID
            self.elementProviderNodeID = element
            self.webAreaProviderNodeID = webArea
            self.fieldKind = fieldKind
        }
    }
    static func nodeID(_ value: String?) -> Int32? {
        guard let value, !value.isEmpty, value.utf8.count <= 10, value.utf8.allSatisfy({ (48...57).contains($0) }),
            let number = Int32(value), number > 0
        else { return nil }
        return number
    }
    /// AXNodeData prints primitive state and the HTML tag first. Its accessibility name,
    /// DOM properties and value are arbitrary text. They must never stand in for renderer attributes.
    static func nativeTextNode(
        description: String, providerNodeID: String, domID: String?, classes: [String]?, names: [String], value: String? = nil
    ) -> Int32? {
        guard let node = nodeID(providerNodeID) else { return nil }
        let prefix = "id=\(node) textField "
        guard description.hasPrefix(prefix) else { return nil }
        var properties = description.dropFirst(prefix.count)
        var states = Set<Substring>()
        while let space = properties.firstIndex(of: " ") {
            let token = properties[..<space]
            guard !token.isEmpty, token.utf8.allSatisfy({ (65...90).contains($0) }) else { break }
            states.insert(token)
            properties = properties[properties.index(after: space)...]
        }
        guard states.contains("EDITABLE"), !states.contains("PROTECTED"), !states.contains("RICHLYEDITABLE")
        else { return nil }

        var tag: Substring?
        if properties.hasPrefix("<") {
            guard let end = properties.range(of: "> "), let domID, let classes else { return nil }
            var markup = properties[properties.index(after: properties.startIndex)..<end.lowerBound]
            if !domID.isEmpty {
                guard markup.hasSuffix("#" + domID) else { return nil }
                markup = markup.dropLast(domID.count + 1)
            }
            if !classes.isEmpty {
                guard let dot = markup.firstIndex(of: "."),
                    markup[markup.index(after: dot)...].split(separator: " ").map({
                        $0.trimmingCharacters(in: .whitespacesAndNewlines)
                    }).filter({ !$0.isEmpty }) == classes else { return nil }
                markup = markup[..<dot]
            }
            guard markup == "input" || markup == "textarea" else { return nil }
            tag = markup
            properties = properties[end.upperBound...]
        } else if properties.hasPrefix("class_name=") {
            // Basic renderer mode omits the HTML tag but can still publish classes.
            // Consume every independently read class before parsing any renderer fields.
            guard let classes else { return nil }
            properties = properties.dropFirst("class_name=".count)
            for item in classes {
                properties = properties.drop(while: { $0.isWhitespace })
                guard properties.hasPrefix(item + " ") else { return nil }
                properties = properties.dropFirst(item.count)
            }
            properties = properties.drop(while: { $0.isWhitespace })
        }
        if properties.hasPrefix("name=") {
            let matching = names.filter { properties.hasPrefix("name=" + $0 + " name_from=") }
            guard let name = matching.max(by: { $0.count < $1.count }) else { return nil }
            properties = properties.dropFirst("name= ".count + name.count)
        }
        // Blink serializes these two integer attributes only for IsTextControl(node).
        // They precede its string attributes. Parse only the recognized prefix of the
        // serializer so a label, custom CSS font or value cannot synthesize this proof.
        guard let selected = properties.range(of: selectionPrefix, options: [.regularExpression, .anchored])
        else { return nil }
        let remainder = properties[selected.upperBound...]
        // AXNodeData prints the text value verbatim among its string attributes.
        // Consume only an exact, independently sampled AXValue at a field boundary;
        // primitive restrictions and the actual input type still have to agree.
        var tokens = remainder.split(separator: " ")
        if let value, !value.isEmpty,
            let key = remainder.range(of: "value="),
            key.lowerBound == remainder.startIndex || remainder[remainder.index(before: key.lowerBound)] == " ",
            remainder[key.upperBound...].hasPrefix(value) {
            let end = remainder.index(key.upperBound, offsetBy: value.count)
            if end == remainder.endIndex || remainder[end] == " " {
                tokens = remainder[..<key.lowerBound].split(separator: " ") + ["value="] + remainder[end...].split(separator: " ")
            }
        }
        guard !tokens.contains(where: { $0.hasPrefix("sel_start=") || $0.hasPrefix("sel_end=") }),
            !tokens.contains("restriction=readonly"), !tokens.contains("restriction=disabled"),
            let actions = tokens.last, actions.hasPrefix("actions="),
            actions.dropFirst("actions=".count).split(separator: ",").contains("setValue")
        else { return nil }
        // Blink includes the real input type for HTML inputs even in basic mode.
        // A native textarea can omit the type and tag, while retaining the multiline state.
        let types = tokens.indices.filter { tokens[$0].hasPrefix("input_type=") }
        if let type = types.first {
            guard tag != "textarea", types.count == 1,
                !tokens[..<type].contains(where: { $0.hasPrefix("value=") }),
                tokens[type].dropFirst("input_type=".count).lowercased() == "text"
            else { return nil }
        } else if tag != "textarea" && (tag != nil || !states.contains("MULTILINE")) {
            return nil
        }
        return node
    }

    private static let selectionPrefix =
        #"^(?:name_from=[a-zA-Z]+ )?(?:clips_children )?(?:busy )?(?:display=[a-z-]+ )?"#
        + #"(?:child_ids=-?\d+(?:,-?\d+)* )?(?:offset_container_id=-?\d+ )?"#
        + #"\([-+.\deE]+, ?[-+.\deE]+\)-\([-+.\deE]+, ?[-+.\deE]+\) (?:action=[a-zA-Z]+ )?"#
        + #"(?:(?:scroll_[xy](?:_min|_max)?|level)=-?\d+ )*sel_start=\d+ sel_end=\d+ "#

    /// A nonempty scalar with no bounds may still be initializing.
    static func waitingProof(_ facts: Facts) -> Proof? {
        guard hasScalarRange(facts), let rect = finiteRectangle(facts.bounds), rect.width == 0, rect.height == 0
        else { return nil }
        return fieldIdentity(facts)
    }

    static func prove(_ facts: Facts) -> Proof? {
        // Chromium computes numeric glyph bounds for static text and atomic text
        // fields. Restrict that evidence to an addressed, writable field below.
        // A zero-size rectangle can also be the AX bridge's fallback.
        guard let field = fieldIdentity(facts) else { return nil }
        if facts.nativeTextNode == field.elementProviderNodeID { return field }
        guard hasScalarRange(facts), let rect = finiteRectangle(facts.bounds),
            rect.size.width > 0, rect.size.height > 0 else { return nil }
        return field
    }

    private static func hasScalarRange(_ facts: Facts) -> Bool {
        guard let length = facts.valueUTF16Length, length > 0 else { return false }
        return facts.rangeLocation == 0 && (1...2).contains(facts.rangeLength) && facts.rangeLength <= length
    }

    private static func finiteRectangle(_ bounds: Bounds) -> CGRect? {
        guard case .rectangle(let rect) = bounds, !rect.isNull, !rect.isInfinite,
            [rect.origin.x, rect.origin.y, rect.size.width, rect.size.height].allSatisfy({ $0.isFinite })
        else { return nil }
        return rect
    }

    private static func fieldIdentity(_ facts: Facts) -> Proof? {
        guard let role = facts.role, let fieldKind = FieldKind(rawValue: role),
            facts.valueWritable == true, facts.enabled == true
        else { return nil }
        switch facts.subrole {
        case .absent, .value(""): break
        default: return nil  // Includes search/secure and uninterpreted subroles.
        }
        switch facts.editable {
        case .absent, .value(true): break
        default: return nil
        }
        let scope = facts.scope, pid = scope.presenterPID
        guard pid > 0, scope.elementPublicPID == pid, scope.elementActualPID == pid, scope.windowPublicPID == pid,
            scope.webAreaPublicPID == pid, scope.webAreaActualPID == pid, let window = scope.originalWindowID,
            window != 0, scope.elementWindowID == window, scope.webAreaWindowID == window, scope.reachedOriginalWindow,
            scope.exactlyOneWebArea, let element = nodeID(scope.elementProviderNodeID),
            let webArea = nodeID(scope.webAreaProviderNodeID), element != webArea
        else { return nil }
        return Proof(presenterPID: pid, windowID: window, element: element, webArea: webArea, fieldKind: fieldKind)
    }
}
