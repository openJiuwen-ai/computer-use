// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Keep provider failures distinct from an absent capability. Apple documents
/// cannotComplete as a messaging failure, not an unsupported attribute.
enum AXRead<Value> {
    case value(Value)
    case unsupported
    case unavailable(AXError)
    case invalid

    var value: Value? {
        if case .value(let value) = self { return value }
        return nil
    }

    static func result(_ error: AXError, _ value: Value?) -> Self {
        switch error {
        case .success: return value.map(Self.value) ?? .unavailable(.noValue)
        case .attributeUnsupported, .notImplemented: return .unsupported
        case .invalidUIElement: return .invalid
        default: return .unavailable(error)
        }
    }
}

@MainActor enum AXAccess {
    static func frame(_ object: AXUIElement) -> CGRect? {
        guard let position = read(object, kAXPositionAttribute).value,
              let frame = rect(position: position, dimensions: read(object, kAXSizeAttribute).value), !frame.isEmpty
        else { return nil }
        return frame
    }

    static func rect(position: CFTypeRef?, dimensions: CFTypeRef?) -> CGRect? {
        guard let position, let dimensions,
            CFGetTypeID(position) == AXValueGetTypeID(), CFGetTypeID(dimensions) == AXValueGetTypeID()
        else { return nil }
        var origin = CGPoint.zero, size = CGSize.zero
        guard AXValueGetValue(unsafeDowncast(position, to: AXValue.self), .cgPoint, &origin),
            AXValueGetValue(unsafeDowncast(dimensions, to: AXValue.self), .cgSize, &size),
            [origin.x, origin.y, size.width, size.height].allSatisfy(\.isFinite), size.width >= 0, size.height >= 0
        else { return nil }
        return CGRect(origin: origin, size: size)
    }

    static func activationPoint(_ element: AXUIElement) -> CGPoint? {
        guard let raw = read(element, "AXActivationPoint").value, CFGetTypeID(raw) == AXValueGetTypeID() else { return nil }
        var point = CGPoint.zero
        return AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cgPoint, &point) ? point : nil
    }

    /// Providers can expose this one boolean attribute as CFNumber 0/1
    /// in a batch and CFBoolean in an individual read.
    nonisolated static func enabledValue(_ value: CFTypeRef?) -> Bool? {
        guard let value, let number = value as? NSNumber else { return nil }
        let type = CFGetTypeID(value)
        guard type == CFBooleanGetTypeID() || type == CFNumberGetTypeID() else { return nil }
        switch number.doubleValue {
        case 0: return false
        case 1: return true
        default: return nil
        }
    }

    static func enabled(_ element: AXUIElement) -> Bool? {
        enabledValue(read(element, kAXEnabledAttribute).value)
    }

    static func element(_ element: AXUIElement, _ key: String) -> AXUIElement? {
        guard let value = read(element, key).value, CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
        return unsafeDowncast(value, to: AXUIElement.self)
    }
    static func read(_ element: AXUIElement, _ key: String) -> AXRead<CFTypeRef> {
        var value: CFTypeRef?
        let status = AXMessaging.optionalObservation(element, unavailable: AXError.cannotComplete) {
            AXUIElementCopyAttributeValue(element, key as CFString, &value)
        }
        return .result(status, value)
    }

    static func writable(_ element: AXUIElement, _ key: String) -> AXRead<Bool> {
        var writable = DarwinBoolean(false)
        let status = AXUIElementIsAttributeSettable(element, key as CFString, &writable)
        return .result(status, writable.boolValue)
    }

    /// An exact edge can survive unreadable siblings. Never traverse an
    /// untyped entry, or infer an empty list from unreadable data.
    nonisolated static func forwardMembers(_ raw: CFTypeRef?) -> [AXUIElement]? {
        let links = typedElements(raw)
        return links.complete || !links.elements.isEmpty ? links.elements : nil
    }

    /// Validate the entire raw array. Swift's conditional CF collection bridge
    /// alone does not establish every member's native type. Empty is complete.
    nonisolated static func completeElements(_ raw: CFTypeRef?, count: Int? = nil) -> [AXUIElement]? {
        let result = typedElements(raw, limit: count ?? .max)
        guard result.complete, count == nil || result.elements.count == count else { return nil }
        return result.elements
    }

    /// Keep verified edges in provider order. Apply the limit before
    /// filtering so a malformed slot never widens the requested range.
    nonisolated static func typedElements(
        _ raw: CFTypeRef?, limit: Int = .max
    ) -> (elements: [AXUIElement], complete: Bool) {
        guard limit >= 0, let raw, CFGetTypeID(raw) == CFArrayGetTypeID(), let members = raw as? [AnyObject]
        else { return ([], false) }
        var elements = [AXUIElement]()
        for member in members.prefix(limit) where CFGetTypeID(member) == AXUIElementGetTypeID() {
            elements.append(unsafeDowncast(member, to: AXUIElement.self))
        }
        return (elements, elements.count == members.count)
    }

    /// Complete, bounded relationship lists. Never load a virtual collection's
    /// unbounded Children merely to establish a small control relationship.
    static func elements(_ element: AXUIElement, _ key: String, limit: Int) -> [AXUIElement]? {
        var count: CFIndex = 0
        let countStatus = AXMessaging.optionalObservation(element, unavailable: AXError.cannotComplete) {
            AXUIElementGetAttributeValueCount(element, key as CFString, &count)
        }
        guard countStatus == .success, count >= 0,
            count <= limit
        else { return nil }
        if count == 0 { return [] }
        var value: CFArray?
        let status = AXMessaging.optionalObservation(element, unavailable: AXError.cannotComplete) {
            AXUIElementCopyAttributeValues(element, key as CFString, 0, count, &value)
        }
        guard status == .success else { return nil }
        return completeElements(value, count: count)
    }
}
