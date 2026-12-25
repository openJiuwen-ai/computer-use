// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Pixel captures and their immutable coordinate mappings are independent of
/// AX nodes and input receiver preparation.
@MainActor final class NativeCapture {
    struct Entry {
        let binding: [String: Any]
        let surface: NativeDirectory.Surface
        let screen: WindowCapture
        let mapping: WindowGeometry.WindowMapping
        // Keep the capture's original declarations, including explicit absence.
        // A later failed getter must not reclassify a known document as a panel.
        // These raw facts are private to the retained image; no AX completeness
        // requirement is added to pixel capture or its public result.
        let windowAttributes: [String: AXRead<CFTypeRef>]
    }
    /// Source sampled in one binding query. Only the unit constructed from
    /// this query borrows it. Delivery checks resolve a new scope each time.
    struct InputScope {
        let entry: Entry
        let blocked: [String]

        @MainActor func input() throws -> Input {
            let mapping = try entry.screen.inputMapping(entry.mapping)
            return Input(entry: entry, mapping: mapping, blocked: blocked)
        }
    }
    struct Input {
        let entry: Entry
        let mapping: WindowGeometry.WindowMapping
        let blocked: [String]
    }
    private let directory: NativeDirectory
    private let sharing: WindowSharing
    private let ocr = CaptureOCR.Reader()
    private var entries = [String: Entry]()
    private var order = [String]()
    private var retainedReferences = Set<String>()

    /// A delivered image remains usable while the SDK still presents its map.
    /// The ordinary history budget applies only to unreferenced observations;
    /// reading another window must not expire an unchanged delivered image.
    nonisolated static func retirements(
        _ order: [String], retaining references: Set<String>, historyLimit: Int = 64
    ) -> Set<String> {
        let unreferenced = order.filter { !references.contains($0) }
        return Set(unreferenced.prefix(max(0, unreferenced.count - historyLimit)))
    }

    init(directory: NativeDirectory, sharing: WindowSharing) {
        self.directory = directory
        self.sharing = sharing
    }

    /// Install the identity and its retention pins together at publication.
    func register(_ entry: Entry, id: String, retainedCaptures: Set<String>?) {
        entries[id] = entry
        order.append(id)
        if let retainedCaptures {
            // Only already-issued native references can hold mappings alive.
            // An empty current delivery set explicitly releases earlier pins.
            retainedReferences = retainedCaptures.intersection(entries.keys)
        }
        let retired = Self.retirements(order, retaining: retainedReferences)
        order.removeAll { retired.contains($0) }
        for id in retired { entries.removeValue(forKey: id) }
    }

    func retained(_ id: String) throws -> Entry {
        guard let entry = entries[id] else {
            throw DriverError("image coordinate mapping expired; capture this window again", code: .snapshotExpired)
        }
        return entry
    }

    private func bindingScope(_ binding: [String: Any]) throws -> InputScope {
        let entry = try retained(string(binding["capture"], label: "capture"))
        guard NSDictionary(dictionary: entry.binding).isEqual(to: binding) else {
            throw DriverError("capture belongs to another input binding", code: .staleTarget)
        }
        let current = try directory.inputWindowScope(
            instance: string(binding["instance"], label: "instance"),
            root: string(binding["rootWindow"], label: "rootWindow"),
            surface: string(binding["surface"], label: "surface"))
        try directory.validateWindow(entry.surface)
        return InputScope(entry: entry, blocked: current.blocked)
    }

    /// Scope checks do not adopt new geometry for an already-started gesture.
    func inputScope(_ binding: [String: Any], continuingDrag: Bool = false) throws -> InputScope {
        let current = try bindingScope(binding)
        try current.entry.screen.validateInputScope(continuingDrag: continuingDrag)
        return current
    }

    func input(_ binding: [String: Any]) throws -> Input {
        try bindingScope(binding).input()
    }

    func capture(
        binding: [String: Any], maxDimension: Int, retainedCaptures: Set<String>? = nil,
        visualText: Bool = false, visualTextConfidence: Bool = false, pixelSource: Bool = false,
        confirmRetainedWindow: Bool = false, catalogue: WindowCataloguePreparation? = nil,
        windowFrame: String? = nil,
        checkDelivery: @MainActor () throws -> Void
    ) async throws -> [String: Any] {
        let instance = try string(binding["instance"], label: "instance")
        let root = try string(binding["rootWindow"], label: "rootWindow")
        let scope = try string(binding["surface"], label: "surface")
        let interval = CaptureInterval()
        let selected = try directory.windowScope(instance: instance, root: root, surface: scope).surface
        if confirmRetainedWindow { try directory.requireCurrentCaptureWindow(selected) }
        let scopeBefore = directory.windowScopeEpoch(selected.owner)
        let screen = WindowCapture(sharing: sharing)
        let native = selected.native
        let mapping: WindowGeometry.WindowMapping?
        var prepared: MediaWindow?
        if let native {
            let earlier = try await catalogue?.take(process: native.process, window: native.mapping.id)
            // Refresh geometry for this new image only. Earlier captures keep
            // their own mapping, and are never repaired by this observation.
            guard let info = WindowServerInfo.window(native.mapping.id),
                let raw = info[kCGWindowBounds as String] as? [String: Any],
                let frame = CGRect(dictionaryRepresentation: raw as CFDictionary), frame.minX.isFinite,
                frame.minY.isFinite, frame.width.isFinite, frame.height.isFinite, frame.width > 1, frame.height > 1
            else { throw DriverError("native window capture geometry is unavailable", code: .observationIncomplete) }
            mapping = .init(
                id: native.mapping.id, pid: native.process.pid, frame: frame,
                title: info[kCGWindowName as String] as? String, width: Int(frame.width.rounded(.up)),
                height: Int(frame.height.rounded(.up)))
            if let earlier, (earlier.liveInterval == nil || windowFrame != nil),
                earlier.matchesCurrentWindow(info, owner: native.process.pid, frame: frame)
            {
                prepared = earlier
            }
            if catalogue != nil, RequestDiagnostics.metrics != nil {
                diagnose([
                    "kind": "window_catalogue_preparation", "received": earlier != nil,
                    "used": prepared != nil, "window": native.mapping.id,
                ])
            }
        } else {
            mapping = nil
        }
        func validateWindowScope() throws {
            let current = try directory.windowScope(instance: instance, root: root, surface: scope).surface
            if confirmRetainedWindow { try directory.requireCurrentCaptureWindow(current) }
        }
        var attributes: [String: AXRead<CFTypeRef>] = [:]
        // An explicitly retained capture already needs a stronger current
        // declaration for this same fixed scope during delivery validation.
        let declaredWindowID = confirmRetainedWindow ? nil : selected.declaredCaptureWindowID
        let captured = try await screen.captureWindow(
            native?.application ?? selected.owner, target: selected.element, nativeTarget: mapping,
            maxDimension: maxDimension, declaredWindowID: declaredWindowID, preparedWindow: prepared,
            windowFrame: windowFrame,
            validateWindowScope: validateWindowScope,
            validateDelivery: { window, validateOriginalWindow in
                // Validate the exact window and operation while the sharing
                // transaction can still roll back an unpublished frame.
                try screen.validateDelivery(window, collectAttributes: {
                    if let element = selected.element {
                        attributes = [
                            kAXRoleAttribute: AXAccess.read(element, kAXRoleAttribute),
                            kAXSubroleAttribute: AXAccess.read(element, kAXSubroleAttribute)
                        ]
                    }
                }, validateScope: validateWindowScope, validateOriginalWindow: validateOriginalWindow)
                try RequestDiagnostics.checkCancellation()
                try checkDelivery()
            })
        var imageBinding = binding
        imageBinding["capture"] = captured.image.id
        let entry = Entry(binding: imageBinding, surface: selected, screen: screen, mapping: captured.window,
                          windowAttributes: attributes)
        register(entry, id: captured.image.id, retainedCaptures: retainedCaptures)
        // Start observing this addressed document when its image is bound. A
        // natural crossing between observation and the first gesture can then
        // qualify the drag without an earlier SDK click.
        NativeWindowTrackingRegion.shared.observeDocument(native?.application ?? selected.owner, window: captured.window)
        var image = captured.image.protocolValue(kind: .window, scope: scope, includePixelSource: pixelSource)
        if visualText {
            image["visualText"] = try await ocr.read(
                instance: instance, root: root, scope: scope, windowID: captured.window.id, frame: captured.window.frame,
                base64: captured.image.png, width: captured.image.width, height: captured.image.height,
                includeConfidence: visualTextConfidence)
        }
        let frame = captured.window.frame
        var result: [String: Any] = [
            "kind": "capture", "binding": binding, "observed": (prepared?.liveInterval ?? interval).observation(),
            "image": image,
            "coordinates": [
                "space": "window-pixels", "origin": "top-left", "nativeSpace": "screen-points",
                "toNative": [
                    frame.width / Double(captured.image.width), 0, 0, frame.height / Double(captured.image.height),
                    frame.minX, frame.minY
                ]
            ]
        ]
        if let scopeBefore, let current = directory.windowScopeEpoch(selected.owner),
            current.incarnation == scopeBefore.incarnation, current.epoch > scopeBefore.epoch {
            result["windowScopeChanged"] = true
        }
        return result
    }
}
