// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import ApplicationServices

/// Production final boundary. Context constrains the original document; exact
/// current physical facts independently authorize only the selected point.
@MainActor enum NativePopupPointerBoundary {
    static func validate<Node, Process>(
        _ proof: NativePopupPointerProof<Node, Process>, original: NativePopupOwnerStamp<Node, Process>?, leaf: Node,
        ancestors: [Node], popup: Node, currentOwner: Node?, facts: NativePopupFacts<Node, Process>,
        sample: () throws -> NativePopupPointerSample<Node>, same: (Node, Node) -> Bool,
        ownerBoundary: (Node, Node) throws -> [String]
    ) throws -> [String] {
        guard let original, original.matches(proof.context, same: same), same(leaf, proof.element), let currentOwner,
            try NativePopupAttachment.confirms(
                original, leaf: leaf, ancestors: ancestors, popup: popup, currentOwner: currentOwner, facts: facts,
                same: same)
        else { throw DriverError("the original popup choice context changed", code: .staleTarget) }
        let blocked = try ownerBoundary(original.popup, original.owner)
        guard blocked.isEmpty else { return blocked }
        guard try proof.accepts(sample(), same: same) else {
            throw DriverError(
                "the original popup choice point is no longer physically confirmed", code: .inputUnavailable)
        }
        return []
    }
}

extension NativeClickContract {
    var usesPopupScope: Bool { popupPointer != nil || qtComboChoice != nil }

    /// Check the retained offer's immutable shape once. Each packet then samples
    /// the original live popup, its owner and the point through that same route.
    @MainActor func popupScope(
        _ command: NativeUnitCommand, resolved: ResolvedNativeTarget, intent: NativeIntent, scopes: any NativeScopeAccess
    ) throws -> (@MainActor () throws -> [String])? {
        guard usesPopupScope else { return nil }
        let contract = resolved.contract, binding = resolved.binding
        guard case .pointer(.click) = contract.unit, contract.actuator == nil, contract.receiver == nil,
            delivery == .windowDirected, !command.foreground
        else { throw DriverError("popup point qualification used by another route", code: .invalidRequest) }

        let captured = binding.wire["capture"] is String
        if let proof = popupPointer {
            guard binding.node != nil, !captured, NativePopupClickPolicy.permitsIntent(intent)
            else { throw DriverError("popup point qualification requires the original choice", code: .invalidRequest) }
            return { try scopes.popupPointerBoundary(command.target, qualification: proof) }
        }
        guard let proof = qtComboChoice,
            (binding.node != nil && proof.capturedPoint == nil && !captured)
                || (binding.node == nil && proof.capturedPoint != nil && captured)
        else { throw DriverError("Qt choice proof used by another route", code: .invalidRequest) }
        return { try scopes.qtComboChoiceBoundary(command.target, qualification: proof) }
    }
}
