// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// A retained image point has its own event-window address. Elements additionally
/// qualify the hit on the retained control before using the same transport.
struct NativeAddressedPointerReceiver {
    enum Qualification: String {
        case unconfirmed, declaredInteraction, sameWindowPoint, originalWindowPoint
        case originalElementPoint, originalElementNeedsExposure, rendererButtonPoint, exposedButtonPoint, exactLocalElementPoint
        case localChildRegion, recreatedOriginalPoint
        case originalElementForegroundGeometry

        var requiresForegroundGeometry: Bool { self == .originalElementForegroundGeometry }

        /// Plain buttons can use a proved, ready local hit even when the
        /// provider's AXPress does not implement the native mouse callback.
        func prefersReadyDirectedClick(ordinaryButton: Bool = false) -> Bool {
            self == .rendererButtonPoint || self == .exposedButtonPoint || self == .localChildRegion
                || self == .recreatedOriginalPoint || (self == .exactLocalElementPoint && ordinaryButton)
        }

        func requirement(captured: Bool) -> NativePointerReadiness.Requirement? {
            switch self {
            case .declaredInteraction: return captured ? .addressedWindow : .contentReceiver
            case .sameWindowPoint, .originalWindowPoint: return captured ? .addressedWindow : nil
            case .originalElementPoint, .originalElementNeedsExposure, .rendererButtonPoint, .exposedButtonPoint,
                .exactLocalElementPoint, .localChildRegion, .recreatedOriginalPoint:
                return captured ? nil : .addressedWindow
            case .originalElementForegroundGeometry: return captured ? nil : .contentReceiver
            case .unconfirmed: return nil
            }
        }
    }
    let role: String?
    let actions: [String]?
    var focusWritable = false
    var selectedTextWritable = false
    var valueWritable = false

    /// One role-scoped query for both retained elements and AX point hits. A
    /// previously sampled focus attribute can be reused, but it does not erase
    /// independent selected-text or ranged-value interaction declarations.
    static func sample(
        role: String?, actions: [String]?, focusWritable: Bool? = nil, writable: (String) -> Bool
    ) -> Self {
        var result = Self(role: role, actions: actions)
        switch role {
        case kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole:
            result.focusWritable = focusWritable ?? writable(kAXFocusedAttribute)
            if !result.focusWritable { result.selectedTextWritable = writable(kAXSelectedTextAttribute) }
        case kAXSliderRole, kAXIncrementorRole:
            result.valueWritable = writable(kAXValueAttribute)
        default: break
        }
        return result
    }

    @MainActor static func query(
        _ element: AXUIElement, role: String?, actions: [String]?, focusWritable: Bool? = nil
    ) -> Self {
        sample(role: role, actions: actions, focusWritable: focusWritable) {
            AXAccess.writable(element, $0).value == true
        }
    }

    /// A scroll preparation point is not the requested click receiver. For a
    /// retained original element, allow exposure before its final hit can be
    /// sampled. A newly exposed element must still prove the same control or its
    /// owned part at the final point before a mouse down.
    var exposureQualification: Qualification {
        supported ? .declaredInteraction : .originalElementNeedsExposure
    }

    /// The owner declares interaction and its qualified passive caption supplies
    /// the right-click point. Dispatch remains a mouse pair.
    static func passiveCaptionContextQualification(
        intent: NativeIntent, ownerRole: String?, ownerActions: [String]?, memberRole: String?, exactMemberHit: Bool
    ) -> Qualification? {
        let singleCheckboxClick = ownerRole == kAXCheckBoxRole && (intent.parameters["count"] as? Int ?? 1) == 1
        guard intent.kind == "click", intent.parameters["button"] as? String == "right",
            ownerRole == kAXStaticTextRole || singleCheckboxClick, ownerActions?.contains(kAXPressAction) == true,
            [kAXStaticTextRole, "AXHeading"].contains(memberRole ?? ""), exactMemberHit
        else { return nil }
        return .declaredInteraction
    }

    /// A retained control can need window preparation before its provider
    /// exposes a usable hit. Admission preserves that obligation; it does not
    /// claim that the coarse window is already the requested receiver. Final
    /// element geometry retains the same parent/frame proof as physical input.
    func retainedElementQualification(
        basis: NativeElementHitSelection.Basis, preparation: NativeElementHitSelection.Preparation,
        exactOriginalHit: Bool, popup: Bool, mouseButton: String, coveredUIKitActivation: Bool = false,
        singleLocalClick: Bool = false, recreatedOriginalHit: Bool = false,
        rendererButton: () throws -> Bool = { false }
    ) rethrows -> Qualification? {
        if !popup, mouseButton == "left", basis == .localChildRegion { return .localChildRegion }
        // An opaque group can advertise Press without giving it the mouse
        // click's semantics. Use the ready mouse route when the current hit
        // has already proved the original live control despite a new AX proxy.
        if singleLocalClick, !popup, mouseButton == "left", preparation == .geometryReady,
            basis == .ownedControlPart, recreatedOriginalHit, role == kAXGroupRole, actions == [kAXPressAction]
        {
            return .recreatedOriginalPoint
        }
        if !popup, preparation == .geometryReady, role == kAXButtonRole, actions?.contains(kAXPressAction) == true,
            mouseButton == "left", coveredUIKitActivation, basis == .exactHit, exactOriginalHit
        {
            return .exposedButtonPoint
        }
        if !popup, preparation == .geometryReady, role == kAXButtonRole, actions?.contains(kAXPressAction) == true,
            ["left", "right", "middle"].contains(mouseButton),
            basis == .ownedControlPart || (basis == .exactHit && exactOriginalHit), try rendererButton()
        {
            // A renderer button receives mouse input at the addressed widget,
            // including a passive child already proved to belong to this button.
            return .rendererButtonPoint
        }
        if basis == .exactHit, exactOriginalHit {
            // A single mouse pair already has the original local element and
            // window at its point. Advertising an unrelated AX action/setter
            // cannot turn that address into a keyboard-focus dependency.
            if singleLocalClick, mouseButton == "left", !popup, preparation == .geometryReady {
                return .exactLocalElementPoint
            }
            return supported ? .declaredInteraction : popup ? .unconfirmed : .originalElementPoint
        }
        guard !popup else { return nil }
        if basis == .nativeTabGroupCenter, role == kAXTabGroupRole, mouseButton == "left", preparation == .geometryReady {
            return .originalElementPoint
        }
        if basis == .ownedControlPart {
            return supported ? .declaredInteraction : .originalElementPoint
        }
        if basis == .coarseAncestorGeometry || basis == .serviceAncestorGeometry || preparation == .foreground {
            return .originalElementForegroundGeometry
        }
        return nil
    }

    func qualification(concreteHit: Bool, sameWindow: Bool) -> Qualification {
        guard concreteHit, sameWindow else { return .unconfirmed }
        return supported ? .declaredInteraction : .sameWindowPoint
    }

    var supported: Bool {
        guard let role else { return false }
        let names = Set(actions ?? [])
        switch role {
        case kAXButtonRole, kAXCheckBoxRole, kAXRadioButtonRole, kAXMenuItemRole, "AXLink":
            return names.contains(kAXPressAction) || names.contains("AXPick")
        case kAXMenuButtonRole, kAXPopUpButtonRole:
            return names.contains(kAXPressAction) || names.contains(kAXShowMenuAction)
        case kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole: return focusWritable || selectedTextWritable
        case kAXSliderRole, kAXIncrementorRole:
            return valueWritable && (names.contains(kAXIncrementAction) || names.contains(kAXDecrementAction))
        default: return false
        }
    }
}
