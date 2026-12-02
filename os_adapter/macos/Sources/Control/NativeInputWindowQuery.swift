// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Read-only public fallback for unavailable WindowServer hit SPI. Apple defines
/// the system-wide AX hit as z-order based. A window catalogue alone cannot
/// establish an input hit through transparent or pass-through windows.
@MainActor enum NativeInputWindowQuery {
    struct PointHit {
        let status: AXError
        let element: AXUIElement?
    }

    struct AccessibilitySample {
        let result: NativeInputWindowHit.Accessibility
        let element: AXUIElement?
    }

    struct PublicIdentity {
        let result: NativeInputWindowHit.Accessibility
        let window: NativeInputWindowHit.PublicWindow?
    }

    static func accessibility(
        at point: CGPoint, retained: WindowGeometry.WindowMapping? = nil, nativeWindow: AXUIElement? = nil
    ) -> NativeInputWindowHit.Accessibility {
        sampleAccessibility(at: point, retained: retained, nativeWindow: nativeWindow).result
    }

    /// Point queries have one implementation; their caller owns whether the
    /// result describes a window hit or supplies optional content routing.
    static func pointHit(at point: CGPoint, application pid: pid_t? = nil) -> PointHit {
        pointHit(at: point, in: pid.map(AXUIElementCreateApplication) ?? AXUIElementCreateSystemWide())
    }

    static func pointHit(at point: CGPoint, in root: AXUIElement) -> PointHit {
        guard point.x.isFinite, point.y.isFinite, abs(point.x) <= Double(Float.greatestFiniteMagnitude),
            abs(point.y) <= Double(Float.greatestFiniteMagnitude)
        else { return .init(status: .illegalArgument, element: nil) }
        var hit: AXUIElement?
        let status = AXUIElementCopyElementAtPosition(root, Float(point.x), Float(point.y), &hit)
        return .init(status: status, element: status == .success ? hit : nil)
    }

    static func sampleAccessibility(
        at point: CGPoint, retained: WindowGeometry.WindowMapping? = nil, nativeWindow: AXUIElement? = nil
    ) -> AccessibilitySample {
        let sample = pointHit(at: point)
        let result: NativeInputWindowHit.Accessibility
        if sample.status == .noValue {
            result = .noElement
        } else if sample.status != .success {
            result = .failed(sample.status.rawValue)
        } else if let hit = sample.element {
            result = windowIdentity(of: hit, at: point, retained: retained, nativeWindow: nativeWindow)
        } else {
            result = .noElement
        }
        return .init(result: result, element: sample.element)
    }

    private static func windowIdentity(
        of hit: AXUIElement, at point: CGPoint, retained: WindowGeometry.WindowMapping?, nativeWindow: AXUIElement?
    ) -> NativeInputWindowHit.Accessibility {
        var pid: pid_t = 0
        guard AXUIElementGetPid(hit, &pid) == .success, pid > 0 else { return .unresolvedWindow }
        let owner: AXUIElement
        if retained?.pid == pid, let nativeWindow, CFEqual(hit, nativeWindow) {
            // An exact retained object needs no additional role/parent labels.
            owner = nativeWindow
        } else {
            guard let value = WindowGeometry.owningWindow(hit, pid: pid, in: retained?.pid == pid ? nativeWindow : nil)
            else { return .unresolvedWindow }
            owner = value
        }

        if let retained, let nativeWindow, pid == retained.pid, CFEqual(owner, nativeWindow) {
            let expected = NativeInputWindowHit.PublicWindow(id: retained.id, pid: retained.pid, frame: retained.frame)
            guard
                NativeInputWindowHit.confirmsRetainedWindow(
                    expected: expected, current: WindowServerInfo.window(retained.id).flatMap(row), at: point)
            else { return .unresolvedWindow }
            return .window(retained.id)
        }
        // The AX hit can identify a covering window. Never relabel it as the
        // retained target just because it has the same PID or overlapping bounds.
        if let id = BackgroundEvents.nativeWindowID(owner) {
            guard let current = WindowServerInfo.window(id).flatMap(row), current.pid == pid,
                current.frame.contains(point)
            else { return .unresolvedWindow }
            return .window(current.id)
        }
        return publicIdentity(of: owner, pid: pid, at: point).result
    }

    /// Resolve this AX window's CG identity when the private AX-window bridge is
    /// absent. This function does not establish a physical input hit. In the hit
    /// fallback its caller already obtained the owner from system-wide AX.
    static func publicIdentity(of window: AXUIElement, pid: pid_t, at point: CGPoint? = nil) -> PublicIdentity {
        var owner: pid_t = 0
        guard AXUIElementGetPid(window, &owner) == .success, owner == pid,
            let frame = WindowGeometry.hint(window)?.frame,
            let rows = CGWindowListCopyWindowInfo(.optionAll, kCGNullWindowID) as? [[String: Any]]
        else { return .init(result: .unresolvedWindow, window: nil) }
        let windows = rows.compactMap(row)
        let result = NativeInputWindowHit.mapPublicWindow(
            pid: pid, frame: frame, at: point ?? CGPoint(x: frame.midX, y: frame.midY), windows: windows)
        if case .window(let id) = result {
            return .init(result: result, window: windows.first { $0.id == id && $0.pid == pid })
        }
        return .init(result: result, window: nil)
    }

    struct CatalogueWindow {
        let id: CGWindowID
        let pid: pid_t
        let frame: CGRect?

        var mapping: NativeInputWindowHit.PublicWindow? {
            frame.map { .init(id: id, pid: pid, frame: $0) }
        }
    }

    /// Ownership survives a missing or unusable bounds field in the same record.
    static func catalogueWindow(_ raw: [String: Any]) -> CatalogueWindow? {
        guard let id = (raw[kCGWindowNumber as String] as? NSNumber)?.uint32Value, id != 0,
            let pid = (raw[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value, pid > 0 else { return nil }
        guard let bounds = raw[kCGWindowBounds as String] as? [String: Any],
            let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary),
            [frame.minX, frame.minY, frame.width, frame.height].allSatisfy(\.isFinite), frame.width > 0,
            frame.height > 0 else { return .init(id: id, pid: pid, frame: nil) }
        return .init(id: id, pid: pid, frame: frame)
    }

    static func sibling(
        _ owner: AXUIElement, mapping: WindowGeometry.WindowMapping
    ) -> NativeInputWindowHit.PublicWindow? {
        var pid: pid_t = 0
        guard AXUIElementGetPid(owner, &pid) == .success, pid == mapping.pid,
            AXAccess.read(owner, kAXRoleAttribute).value as? String == kAXWindowRole,
            let id = BackgroundEvents.nativeWindowID(owner), id != mapping.id,
            let rows = CGWindowListCopyWindowInfo(.optionIncludingWindow, id) as? [[String: Any]],
            let sibling = rows.lazy.compactMap(Self.row).first(where: { $0.id == id }),
            sibling.pid == pid
        else { return nil }
        return sibling
    }

    static func row(_ raw: [String: Any]) -> NativeInputWindowHit.PublicWindow? {
        catalogueWindow(raw)?.mapping
    }
}
