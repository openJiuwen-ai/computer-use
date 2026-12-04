// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// The native original bound to one B object call. Window exposure and object identity
/// are separate facts: a recycled AX proxy can still occupy exactly the previous point.
@MainActor struct IsolatedObjectTarget {
    let foreground: NativeGlobalClickTarget
    let geometry: IsolatedObjectGeometry
    var checkCloseControl: () throws -> Void = {
        throw DriverError("the original window close control is unavailable", code: .inputUnavailable)
    }

    var recordCompletedWebGesture: (CGPoint) -> Void = { _ in }

    func samePhysicalWindow(as other: Self) -> Bool {
        foreground.window != nil && foreground.window == other.foreground.window
            && foreground.application.isEqual(other.foreground.application)
    }

    func windowFrame() throws -> CGRect {
        guard let id = foreground.window, !foreground.application.isTerminated,
              let row = WindowServerInfo.window(id).flatMap(NativeInputWindowQuery.row),
              row.pid == foreground.application.processIdentifier
        else { throw DriverError("the bound physical window is unavailable", code: .inputUnavailable) }
        return row.frame
    }

    func pageSize() throws -> CGSize {
        let window = try foreground.window.map { _ in try windowFrame() }
        let element = foreground.element
        return try IsolatedObjectGeometry.pageSize(window: window, element: element.flatMap(AXAccess.frame),
                                                   viewport: try element.flatMap(IsolatedObjectGeometry.scrollViewport))
    }

    func requireElementHit(at point: CGPoint, in application: pid_t? = nil) throws {
        guard foreground.element != nil else { return }
        guard let hit = NativeInputWindowQuery.pointHit(at: point, application: application).element else {
            throw DriverError("the accessibility receiver at the bound point is unavailable", code: .inputUnavailable)
        }
        try requireElementReceiver(hit)
    }

    func requireElementReceiver(_ hit: AXUIElement) throws {
        guard let element = foreground.element else { return }
        if CFEqual(hit, element) { return }
        let provider = BackgroundEvents.accessibilityProcessID(element) ?? foreground.application.processIdentifier
        guard try NativeAnchoredWheelHit.contains(hit, anchor: element, provider: provider, canContinue: {
            try RequestDiagnostics.checkCancellation()
            return true
        }) else { throw DriverError("another control covers the bound element", code: .inputUnavailable) }
    }

    func verifiedPoint() throws -> CGPoint {
        let center = try geometry.checkedPoint(foreground.exposedPoint)
        do { try requireElementHit(at: center); return center }
        catch let error as DriverError where error.code == .inputUnavailable {
            guard let element = foreground.element, var bounds = AXAccess.frame(element) else { throw error }
            if foreground.window != nil { bounds = bounds.intersection(try windowFrame()) }
            for candidate in NativeAnchoredWheelHit.candidates(in: bounds) where candidate.point != center {
                try RequestDiagnostics.checkCancellation()
                if let window = foreground.window, BackgroundEvents.inputWindow(at: candidate.point) != window { continue }
                do { try requireElementHit(at: candidate.point); return candidate.point }
                catch let conflict as DriverError where conflict.code == .inputUnavailable { continue }
            }
            throw error
        }
    }
}

@MainActor struct IsolatedObjectGeometry {
    let validate: () throws -> Void

    func checkedPoint(_ locate: () throws -> CGPoint) throws -> CGPoint {
        try validate()
        return try locate()
    }

    static func pageSize(window: CGRect?, element: CGRect?, viewport: CGRect?) throws -> CGSize {
        let bounds = viewport ?? element ?? window
        guard let bounds else { throw DriverError("scroll receiver has no visible viewport", code: .inputUnavailable) }
        let visible = window.map(bounds.intersection) ?? bounds
        guard !visible.isEmpty, !visible.isInfinite else {
            throw DriverError("scroll receiver has no visible viewport", code: .inputUnavailable)
        }
        return visible.size
    }

    /// Use the closest evidenced scrolling viewport. A label or row inside the list
    /// supplies a wheel hit but its own fifteen-pixel height is not a page of that list.
    static func scrollViewport(_ element: AXUIElement) throws -> CGRect? {
        try scrollViewport(element, same: { CFEqual($0, $1) }, role: {
            AXAccess.read($0, kAXRoleAttribute).value as? String
        }, frame: AXAccess.frame, hasScrollBar: {
            AXAccess.element($0, kAXVerticalScrollBarAttribute) != nil
                || AXAccess.element($0, kAXHorizontalScrollBarAttribute) != nil
        }, parent: { AXAccess.element($0, kAXParentAttribute) })
    }

    static func scrollViewport<Node>(
        _ element: Node, same: (Node, Node) -> Bool, role: (Node) -> String?, frame: (Node) -> CGRect?,
        hasScrollBar: (Node) -> Bool, parent: (Node) -> Node?
    ) throws -> CGRect? {
        var next: Node? = element, seen = [Node](), innerList: CGRect?
        while let node = next, seen.count < 24, !seen.contains(where: { same($0, node) }) {
            try RequestDiagnostics.checkCancellation()
            let kind = role(node)
            if kind == kAXWindowRole || kind == kAXApplicationRole { break }
            let list = [kAXListRole, kAXTableRole, kAXOutlineRole].contains(kind ?? "")
            if kind == kAXScrollAreaRole || (list || kind == kAXGroupRole) && hasScrollBar(node) {
                if let bounds = frame(node) {
                    return innerList.map(bounds.intersection) ?? bounds
                }
            }
            if list, innerList == nil { innerList = frame(node) }
            seen.append(node)
            next = parent(node)
        }
        return innerList
    }

    /// A newly covered endpoint can no longer receive a named drop. AppKit's own
    /// dragging-level window is expected feedback during a held gesture.
    static func checkHeldDropWindow(
        expected: CGWindowID, hit: NativeInputWindowHit, isDragImage: (CGWindowID) -> Bool, verifyElement: () throws -> Void = {}
    ) throws {
        if let current = hit.windowID {
            guard current == expected || isDragImage(current) else {
                throw DriverError("another window covers the original drop receiver", code: .inputUnavailable)
            }
        }
        if hit.windowServer == .noWindow {
            throw DriverError("no window receives the drop at the original endpoint", code: .inputUnavailable)
        }
        // AppKit's drag image is presentation. Confirm the object underneath it
        // through the original application's accessibility provider.
        try verifyElement()
    }

    /// A named drop receiver moves with its original window. A resize changes the
    /// interpolation basis, so release once at the last position already delivered.
    static func heldPoint(_ point: CGPoint, from original: CGRect, in current: CGRect) throws -> CGPoint {
        guard original.size == current.size else {
            throw DriverError("the bound drag window resized during the gesture", code: .inputUnavailable)
        }
        return CGPoint(x: point.x + (current.minX - original.minX), y: point.y + (current.minY - original.minY))
    }
}
