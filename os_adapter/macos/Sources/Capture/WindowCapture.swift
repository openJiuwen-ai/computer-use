// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
@preconcurrency import ScreenCaptureKit

@MainActor final class WindowCapture {
    typealias WindowMapping = WindowGeometry.WindowMapping
    private let observation: CapturedWindowIdentity
    private let sharing: WindowSharing?
    init(sharing: WindowSharing? = nil, observation: CapturedWindowIdentity = CapturedWindowIdentity()) {
        self.sharing = sharing
        self.observation = observation
    }

    static func requiresLocalPreflight(picker: Bool, live: Bool, delegated: Bool) -> Bool {
        // The media service preflights every window.pixels request before
        // touching its owned stream, including a reused one.
        !picker && !(live && delegated)
    }

    static func pixelDimensions(_ size: CGSize, maxDimension: Int?) -> (width: Int, height: Int) {
        let scale = maxDimension.map { min(1, CGFloat($0) / max(size.width, size.height)) } ?? 1
        func pixels(_ points: CGFloat) -> Int {
            let rounded = (points * scale).rounded(.up)
            // A floating-point product at the cap can round up by one pixel.
            if let maxDimension, rounded >= CGFloat(maxDimension) { return maxDimension }
            return max(1, Int(rounded))
        }
        return (pixels(size.width), pixels(size.height))
    }

    /// A successful window capture can contain no visible pixels. Check only
    /// formats whose alpha can be preserved exactly in an 8-bit alpha bitmap.
    static func requireVisiblePixels(_ image: CGImage) throws {
        guard !image.isMask, image.bitsPerComponent == 8, !image.bitmapInfo.contains(.floatComponents) else { return }
        switch image.alphaInfo {
        case .first, .last, .premultipliedFirst, .premultipliedLast, .alphaOnly: break
        default: return
        }
        guard let alpha = CGContext(
            data: nil, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.alphaOnly.rawValue
        ), let data = alpha.data else { return }
        alpha.setBlendMode(.copy)
        alpha.interpolationQuality = .none
        alpha.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        let bytes = data.assumingMemoryBound(to: UInt8.self)
        for row in 0..<image.height {
            let pixels = UnsafeBufferPointer(start: bytes + row * alpha.bytesPerRow, count: image.width)
            if pixels.contains(where: { $0 != 0 }) { return }
        }
        throw DriverError("window screenshot contains no visible pixels", code: .observationIncomplete)
    }

    func validate(_ mapping: WindowMapping) throws { try observation.validate(mapping) }

    func validateDelivery(
        _ mapping: WindowMapping, collectAttributes: () -> Void, validateScope: () throws -> Void,
        validateOriginalWindow: () throws -> Void
    ) throws {
        // Optional provider reads can outlast the last live window declaration.
        try RequestDiagnostics.checkCancellation()
        collectAttributes()
        try RequestDiagnostics.checkCancellation()
        try validateScope()
        try validate(mapping)
        try validateOriginalWindow()
    }

    func validateInputScope(continuingDrag: Bool = false) throws {
        do { try observation.validateObservation() }
        catch is CapturedWindowIdentity.DocumentEvidenceUnavailable where continuingDrag {
            // After its down, the drag still checks the original native receiver.
            // A proved replacement throws independently of this missing AX read.
        }
    }

    func inputMapping(_ mapping: WindowMapping) throws -> WindowMapping { try observation.inputMapping(mapping) }

    /// A hover may translate the original image before its first input.
    /// Project each planned event once, including a paired release.
    @MainActor struct PositionedImage {
        private var plannedOrigin: CGPoint?
        private var shift = CGSize.zero

        mutating func confirm(
            _ retained: WindowMapping, screen: WindowCapture
        ) throws -> WindowMapping {
            let current = try screen.observation.positionedInputMapping(retained)
            // A renewed hover can trigger a second check. The retained
            // frame follows the window, but the planned points never move.
            let base = plannedOrigin ?? retained.frame.origin
            plannedOrigin = base
            shift = CGSize(width: current.frame.minX - base.x, height: current.frame.minY - base.y)
            return current
        }

        func point(_ planned: CGPoint) -> CGPoint {
            CGPoint(x: planned.x + shift.width, y: planned.y + shift.height)
        }
    }

    @discardableResult func validateInputGeometry(
        _ mapping: WindowMapping, continuingDrag: Bool = false
    ) throws -> WindowMapping {
        try observation.validateGeometry(mapping, continuingDrag: continuingDrag)
    }

    func captureWindow(
        _ app: NSRunningApplication, target: AXUIElement? = nil, nativeTarget: WindowMapping? = nil,
        maxDimension: Int? = nil, declaredWindowID: CGWindowID? = nil, maximumAttempts: Int? = nil,
        preparedWindow: MediaWindow? = nil, windowFrame: String? = nil,
        validateWindowScope: @MainActor () throws -> Void,
        validateDelivery: @MainActor (WindowMapping, @MainActor () throws -> Void) throws -> Void
    ) async throws -> (image: CapturedImage, window: WindowMapping) {
        let metric = RequestDiagnostics.metrics?.start(.windowCapture)
        defer { metric?.end() }
        let queryTiming = NativeWindowQueryTiming.start(enabled: RequestDiagnostics.metrics != nil) {
            ["source": "windowCapture", "pid": app.processIdentifier]
        }
        var outcome = "error"
        defer { queryTiming?.finish(outcome: outcome) }
        try RequestDiagnostics.checkObservationBudget()
        let pickerOnly = sharing?.pickerOnly == true
        if Self.requiresLocalPreflight(
            picker: pickerOnly, live: windowFrame != nil, delegated: CaptureServiceChannel.isAvailable
        ) {
            let metric = RequestDiagnostics.metrics?.start(.capturePermissionPreflight)
            defer { metric?.end() }
            guard CGPreflightScreenCaptureAccess() else {
                throw DriverError(
                    "screen recording permission denied", code: .desktopUnavailable, captureAccessUnavailable: true)
            }
        }
        let application: BackgroundTarget
        let retainedTarget: AXUIElement?
        var retainedWindow: CGWindowID?
        var attemptTarget = nativeTarget
        do {
            let metric = RequestDiagnostics.metrics?.start(.captureStartupScope)
            defer { metric?.end() }
            application = NativeWindowQueryTiming.measure(queryTiming, "startup.processIdentity") { BackgroundTarget(app) }
            do {
                let metric = RequestDiagnostics.metrics?.start(.captureTargetResolution)
                defer { metric?.end() }
                retainedTarget = target ?? (nativeTarget == nil
                    ? WindowGeometry.inputWindow(pid: app.processIdentifier, queryTiming: queryTiming) : nil)
            }
            do {
                let metric = RequestDiagnostics.metrics?.start(.captureDocumentIdentity)
                defer { metric?.end() }
                try observation.beginCapture(retainedTarget, nativeTarget: nativeTarget, queryTiming: queryTiming)
            }
            do {
                let metric = RequestDiagnostics.metrics?.start(.captureWindowHint)
                defer { metric?.end() }
                if let nativeTarget {
                    retainedWindow = nativeTarget.id
                } else if let retainedTarget {
                    let hint: WindowSelection.Hint? = NativeWindowQueryTiming.measure(
                        queryTiming, "startup.windowHint", root: retainedTarget
                    ) { @MainActor in
                        WindowGeometry.hint(retainedTarget, onWindowsRead: nil, queryTiming: queryTiming)
                    }
                    retainedWindow = hint?.id
                } else {
                    retainedWindow = nil
                }
            }
        }
        func validateOriginalScope(checkDeclaration: Bool) throws {
            let metric = RequestDiagnostics.metrics?.start(.captureRetryScope)
            defer { metric?.end() }
            try RequestDiagnostics.checkCancellation()
            try sharing?.checkAvailable()
            try application.validate()
            do {
                let metric = RequestDiagnostics.metrics?.start(.captureDocumentIdentity)
                defer { metric?.end() }
                try observation.validateObservation(queryTiming: queryTiming)
            }
            var current: [String: Any]?
            if let retainedWindow {
                guard let info = WindowServerInfo.window(retainedWindow) else {
                    throw DriverError("the original screenshot window is no longer confirmed", code: .observationIncomplete)
                }
                guard (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == app.processIdentifier else {
                    throw ObservationChanged("the original screenshot window changed owner")
                }
                if checkDeclaration { try sharing?.validateCaptureStream(for: retainedWindow) }
                if windowFrame != nil { current = info }
                if checkDeclaration, retainedWindow == declaredWindowID, let retainedTarget, !app.isHidden {
                    let onScreen = (info[kCGWindowIsOnscreen as String] as? NSNumber)?.boolValue
                        ?? WindowServerInfo.onScreenWindows()?.contains(retainedWindow)
                    try WindowCaptureDeclaration.requireCurrent(
                        retainedWindow, target: retainedTarget, onScreen: onScreen, hidden: app.isHidden,
                        readWindows: {
                            let root = AXUIElementCreateApplication(app.processIdentifier)
                            AXUIElementSetMessagingTimeout(root, 0.05)
                            return AXAccess.read(root, kAXWindowsAttribute)
                        },
                        readMinimized: { AXAccess.read(retainedTarget, kAXMinimizedAttribute) })
                }
            }
            if checkDeclaration, let attemptTarget {
                try observation.validateCaptureGeometry(attemptTarget, current: current)
            }
        }
        var firstCatalogue = preparedWindow
        var liveName = windowFrame
        let result = try await WindowCaptureRetry.run(
            maximumAttempts: maximumAttempts ?? (RequestDiagnostics.deadline == nil ? 4 : Int.max),
            check: RequestDiagnostics.checkObservationBudget,
            validateOriginalScope: {
                try validateWindowScope()
                try validateOriginalScope(checkDeclaration: false)
                if let nativeTarget { attemptTarget = try observation.captureBasis(nativeTarget) }
            },
            permits: { WindowCaptureRetry.permits($0, originalWindowKnown: retainedWindow != nil) },
            onRetry: { error, attempt in
                // A stream-specific mismatch must not loop on the same live evidence.
                liveName = nil
                RequestDiagnostics.metrics?.count(.observationRetry)
                diagnose(["kind": "window_capture_retry", "attempt": attempt,
                          "window": retainedWindow as Any? ?? NSNull(), "reason": String(describing: error)])
            }, sharing: sharing
        ) {
            let result: (image: CapturedImage, window: WindowMapping)
            if let sharing, pickerOnly {
                result = try await self.capturePickerWindow(
                    app, sharing: sharing, retainedWindow: retainedWindow, nativeTarget: attemptTarget,
                    maxDimension: maxDimension, queryTiming: queryTiming)
            } else {
                // The live catalogue was matched to the current owner and
                // drawable bounds at acquisition. No new catalogue is needed.
                if liveName == nil || firstCatalogue?.liveInterval == nil {
                    try await self.checkDrawableGeometry(app, window: retainedWindow)
                }
                let deadline = retainedWindow == nil ? nil : WindowCaptureRetry.catalogueDeadline
                result = try await WindowCaptureRetry.selecting(until: deadline) { selected in
                    defer { firstCatalogue = nil }
                    return try await self.captureWindowOnce(
                        app, target: retainedTarget, nativeTarget: attemptTarget, retainedWindow: retainedWindow,
                        preparedWindow: firstCatalogue, windowFrame: liveName,
                        maxDimension: maxDimension, queryTiming: queryTiming, selected: { id in
                            retainedWindow = id
                            selected()
                        })
                }
            }
            try validateDelivery(result.window, { try validateOriginalScope(checkDeclaration: true) })
            return result
        }
        if result.image.windowFrame != nil { sharing?.didValidateFrame(result.window.id) }
        outcome = "ok"
        if pickerOnly {
            diagnose(["kind": "window_picker_capture", "phase": "deliveryValidated",
                      "window": result.window.id, "pid": result.window.pid, "captureID": result.image.id])
        }
        return result
    }

    private func checkDrawableGeometry(_ app: NSRunningApplication, window id: CGWindowID?) async throws {
        // ScreenCaptureKit excludes these dimensions below. Wait only for the
        // original window to acquire drawable geometry; a catalogue request
        // for an impossible mapping may itself stall inside the system service.
        if let id, let info = WindowServerInfo.window(id),
            (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == app.processIdentifier,
            let bounds = info[kCGWindowBounds as String] as? [String: Any],
            let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary),
            frame.width <= 1 || frame.height <= 1
        {
            let remaining = (WindowCaptureRetry.catalogueDeadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
            try await Task.sleep(for: .seconds(max(0, min(0.04, remaining))))
            throw WindowCapturePending(description: "no capturable application window",
                                       catalogue: .noDrawableGeometry)
        }
    }

    private func capturePickerWindow(
        _ app: NSRunningApplication, sharing: WindowSharing, retainedWindow: CGWindowID?, nativeTarget: WindowMapping?,
        maxDimension: Int?, queryTiming: NativeWindowQueryTiming?
    ) async throws -> (image: CapturedImage, window: WindowMapping) {
        try RequestDiagnostics.checkObservationBudget()
        let interval = CaptureInterval()
        guard let id = retainedWindow, let info = WindowServerInfo.window(id),
            (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == app.processIdentifier,
            let raw = info[kCGWindowBounds as String] as? [String: Any],
            let frame = CGRect(dictionaryRepresentation: raw as CFDictionary),
            [frame.minX, frame.minY, frame.width, frame.height].allSatisfy(\.isFinite), frame.width > 1, frame.height > 1
        else { throw DriverError("the original picker capture window is unconfirmed", code: .observationIncomplete) }
        if let nativeTarget, nativeTarget.frame != frame {
            throw WindowCapturePending(description: "the original window changed geometry before picker capture")
        }
        let dimensions = Self.pixelDimensions(frame.size, maxDimension: maxDimension ?? 4096)
        let mapping = WindowMapping(
            id: id, pid: app.processIdentifier, frame: frame, title: info[kCGWindowName as String] as? String,
            width: dimensions.width, height: dimensions.height)
        try observation.prepareForPixels(nativeTarget: nativeTarget, queryTiming: queryTiming)
        let image = try await sharing.pickerImage(mapping, owner: app)
        let current = WindowServerInfo.window(id)
        let foreground = NSWorkspace.shared.frontmostApplication
        let windowState = CapturedImage.WindowState(
            sampledAt: CaptureClock.now(), onScreen: (current?[kCGWindowIsOnscreen as String] as? NSNumber)?.boolValue,
            ownerForeground: foreground.map { !$0.isTerminated && $0.processIdentifier == app.processIdentifier })
        let result = try finishWindowImage(WindowPixels(image), mapping: mapping, interval: interval, windowState: windowState)
        diagnose(["kind": "window_picker_capture", "phase": "pixelsReady", "window": mapping.id, "pid": mapping.pid])
        return result
    }

    private func captureWindowOnce(
        _ app: NSRunningApplication, target: AXUIElement?, nativeTarget: WindowMapping?, retainedWindow: CGWindowID?,
        preparedWindow: MediaWindow?, windowFrame: String?, maxDimension: Int?,
        queryTiming: NativeWindowQueryTiming?, selected: (CGWindowID) -> Void
    ) async throws -> (image: CapturedImage, window: WindowMapping) {
        try RequestDiagnostics.checkObservationBudget()
        let interval = preparedWindow?.liveInterval ?? CaptureInterval()
        let requestedAt = mach_absolute_time()
        var windows: [MediaWindow]
        if windowFrame != nil, let preparedWindow, preparedWindow.liveInterval != nil,
            preparedWindow.windowID == retainedWindow, preparedWindow.frame == nativeTarget?.frame
        {
            windows = [preparedWindow]
        } else if windowFrame != nil, let retainedWindow, sharing?.startedWindowIDs.contains(retainedWindow) == true,
            let current = MediaWindow.current(retainedWindow, owner: app.processIdentifier)
        {
            windows = [current]
        } else if let preparedWindow, preparedWindow.windowID == retainedWindow,
            nativeTarget?.id == preparedWindow.windowID, nativeTarget?.frame == preparedWindow.frame
        {
            windows = [preparedWindow]
        } else {
            let metric = RequestDiagnostics.metrics?.start(.captureEnumeration)
            defer { metric?.end() }
            windows = try await MediaWindow.windows(of: app)
        }
        try RequestDiagnostics.checkObservationBudget()
        if let retainedWindow { windows = windows.filter { $0.windowID == retainedWindow } }
        if let nativeTarget {
            guard nativeTarget.pid == app.processIdentifier else {
                throw DriverError("native screenshot target belongs to another process", code: .staleTarget)
            }
            do {
                let metric = RequestDiagnostics.metrics?.start(.captureIdentityValidation)
                defer { metric?.end() }
                try observation.validateCaptureGeometry(nativeTarget)
            }
            windows = windows.filter { $0.windowID == nativeTarget.id }
        }
        // A popup can own the focused control while AXFocusedWindow still names
        // its underlying dialog. Capture the window containing the actual focus.
        let hint: WindowSelection.Hint?
        do {
            let metric = RequestDiagnostics.metrics?.start(.captureWindowHint)
            defer { metric?.end() }
            if let nativeTarget {
                hint = WindowSelection.Hint(frame: nativeTarget.frame, title: nativeTarget.title ?? "", id: nativeTarget.id)
            } else {
                let resolvedTarget: AXUIElement? = target
                    ?? WindowGeometry.inputWindow(pid: app.processIdentifier, queryTiming: queryTiming)
                if let resolvedTarget {
                    hint = NativeWindowQueryTiming.measure(queryTiming, "attempt.windowHint", root: resolvedTarget) { @MainActor in
                        WindowGeometry.hint(resolvedTarget, onWindowsRead: nil, queryTiming: queryTiming)
                    }
                } else {
                    hint = nil
                }
            }
        }
        if target != nil && hint == nil { throw DriverError("selected window has no usable screenshot identity") }
        // Native modal panels may be above layer 0. Include them when AX (or an
        // existing observation) identifies the window, not as arbitrary fallbacks.
        if hint == nil { windows = windows.filter { $0.windowLayer == 0 } }
        let candidates = windows.map {
            WindowSelection.Candidate(id: $0.windowID, frame: $0.frame, title: $0.title ?? "", visible: $0.isOnScreen)
        }
        guard let id = WindowSelection.select(candidates, hint: hint, requireUnique: target != nil),
            let window = windows.first(where: { $0.windowID == id })
        else {
            if let conflict = WindowSelection.geometryConflict(candidates, hint: hint), let expected = hint?.frame {
                let source = nativeTarget == nil ? "accessibility" : "observed"
                throw WindowCapturePending(description:
                    """
                    window screenshot geometry disagrees for native window \(conflict.id): \
                    \(source)=\(expected), ScreenCaptureKit=\(conflict.frame); window identity is known, but \
                    a safe screenshot coordinate mapping is unavailable; read the window again after its \
                    layout settles
                    """, catalogue: .geometryMismatch(expected: expected, candidate: conflict.frame))
            }
            let details = candidates.sorted { $0.visible && !$1.visible }.prefix(6).map {
                "\($0.id):\(String(reflecting: $0.title)) \($0.frame) visible=\($0.visible)"
            }.joined(separator: "; ")
            let focused = hint.map { " focused=\(String(reflecting: $0.title)) \(String(describing: $0.frame));" } ?? ""
            let description = """
                \(windows.isEmpty
                    ? "no capturable application window"
                    : "window screenshot target is ambiguous or not ready")\
                ;\(focused) candidates=\(candidates.count) [\(details)]
                """
            if retainedWindow != nil { throw WindowCapturePending(description: description, catalogue: .missingCandidate) }
            throw DriverError(description)
        }
        // SCWindow comes from the enumeration above; foreground is a separate
        // sample. sampledAt bounds completion of these non-atomic state reads,
        // not the window's last draw time. Do not infer covering windows here.
        let onScreen = window.isOnScreen
        let foreground = NSWorkspace.shared.frontmostApplication
        let ownerForeground: Bool?
        if let foreground, !app.isTerminated, !foreground.isTerminated {
            ownerForeground = foreground.processIdentifier == app.processIdentifier
        } else {
            ownerForeground = nil
        }
        let windowState = CapturedImage.WindowState(
            sampledAt: CaptureClock.now(), onScreen: onScreen, ownerForeground: ownerForeground)
        let dimensions = Self.pixelDimensions(window.frame.size, maxDimension: maxDimension)
        let mapping = WindowMapping(
            id: window.windowID, pid: app.processIdentifier, frame: window.frame, title: window.title,
            width: dimensions.width, height: dimensions.height)
        selected(mapping.id)
        try RequestDiagnostics.checkObservationBudget()
        do {
            let metric = RequestDiagnostics.metrics?.start(.captureIdentityValidation)
            defer { metric?.end() }
            // Selection has fixed the physical window above. Sample the
            // original AX object for document evidence before acquiring pixels.
            try observation.prepareForPixels(nativeTarget: nativeTarget, queryTiming: queryTiming)
        }
        try RequestDiagnostics.checkObservationBudget()
        let frameName = onScreen ? windowFrame : nil
        if let frameName, let sharing,
           window.native != nil || sharing.hasLiveStream(mapping.id) || !CaptureServiceChannel.shared.hasWindowService() {
            let pixels = try await sharing.windowPixels(mapping, source: window.native, after: requestedAt)
            if try Self.transfer(pixels.image, mapping: mapping, sharing: sharing, name: frameName) {
                return try finishWindowImage(
                    png: "", mapping: mapping, interval: interval, windowState: windowState,
                    pixelSource: pixels.pixelSource(mapping), windowFrame: frameName)
            }
            return try finishWindowImage(pixels, mapping: mapping, interval: interval, windowState: windowState)
        }
        if let native = window.native {
            let image = try await Self.readPixels(native, mapping: mapping, sharing: sharing)
            return try finishWindowImage(image, mapping: mapping, interval: interval, windowState: windowState)
        }
        var fields = MediaWindowMapping.encode(mapping)
        fields["catalogue"] = window.catalogue
        fields["claim"] = sharing?.claimForRemotePixels()
        if let frameName {
            fields["windowFrame"] = frameName
            fields["requestedAt"] = requestedAt
            fields["repaint"] = sharing?.repaintThreshold(mapping.id)
        }
        let result = try await CaptureServiceChannel.shared.call("window.pixels", fields)
        let source = (result["pixelSource"] as? [String: Any])?.compactMapValues { value -> (any Sendable)? in
            if let text = value as? String { return text }
            return value as? Int
        }
        if let frameName, result["windowFrame"] as? String == frameName {
            return try finishWindowImage(
                png: "", mapping: mapping, interval: interval, windowState: windowState,
                pixelSource: source, windowFrame: frameName)
        }
        guard let png = result["png"] as? String else { throw DriverError("capture service returned no window image") }
        return try finishWindowImage(
            png: png, mapping: mapping, interval: interval, windowState: windowState, pixelSource: source)
    }

    static func transfer(_ image: CGImage, mapping: WindowMapping, sharing: WindowSharing, name: String) throws -> Bool {
        try RequestDiagnostics.checkCancellation()
        guard image.width == mapping.width, image.height == mapping.height else {
            throw DriverError("unexpected window screenshot dimensions")
        }
        if sharing.transfer.publish(image, name: name) { return true }
        // The one-shot PNG fallback must preserve the original visibility error.
        try requireVisiblePixels(image)
        return false
    }

    static func readPixels(_ window: SCWindow, mapping: WindowMapping, sharing: WindowSharing?) async throws -> WindowPixels {
        let checkpoint = mach_absolute_time()
        let configuration = SCStreamConfiguration()
        configuration.width = mapping.width
        configuration.height = mapping.height
        configuration.showsCursor = false
        configuration.scalesToFit = true
        configuration.ignoreShadowsSingleWindow = true
        configuration.ignoreGlobalClipSingleWindow = true
        if #available(macOS 14.2, *) {
            // Otherwise a sheet may be rendered together with its parent, scaled
            // into the sheet-sized PNG. That would silently corrupt click coordinates.
            configuration.includeChildWindows = false
        }
        let image: WindowPixels
        do {
            let metric = RequestDiagnostics.metrics?.start(.captureJoin)
            let began = ProcessInfo.processInfo.systemUptime
            var outcome = "error"
            defer {
                metric?.end()
                diagnose(["kind": "window_capture_join", "phase": "joined", "window": mapping.id,
                          "outcome": outcome, "durationMs": (ProcessInfo.processInfo.systemUptime - began) * 1000])
            }
            // Both branches consume this same fresh SCWindow on MainActor.
            // They share no pixels/filter result, and their intervals overlap:
            // captureJoin is elapsed time; sharing + pixels must not be summed.
            image = try await WindowCaptureJoin.run(check: {
                try sharing?.checkAvailable()
            }, include: {
                let metric = RequestDiagnostics.metrics?.start(.captureSharing)
                let began = ProcessInfo.processInfo.systemUptime
                var outcome = "error"
                diagnose(["kind": "window_capture_join", "phase": "sharingBegan", "window": mapping.id,
                          "uptime": began])
                defer {
                    metric?.end()
                    diagnose(["kind": "window_capture_join", "phase": "sharingEnded", "window": mapping.id,
                              "uptime": ProcessInfo.processInfo.systemUptime, "outcome": outcome])
                }
                try await sharing?.include(window)
                outcome = "ok"
            }, pixels: {
                try RequestDiagnostics.checkObservationBudget()
                let metric = RequestDiagnostics.metrics?.start(.capturePixels)
                let began = ProcessInfo.processInfo.systemUptime
                var outcome = "error"
                diagnose(["kind": "window_capture_join", "phase": "pixelsBegan", "window": mapping.id,
                          "uptime": began])
                defer {
                    metric?.end()
                    diagnose(["kind": "window_capture_join", "phase": "pixelsEnded", "window": mapping.id,
                              "uptime": ProcessInfo.processInfo.systemUptime, "outcome": outcome])
                }
                if let live = try await FrameStreamPool.pixels(mapping, after: checkpoint),
                   (try? requireVisiblePixels(live.image)) != nil {
                    try sharing?.checkAvailable()
                    try RequestDiagnostics.checkObservationBudget()
                    diagnose(["kind": "window_capture_live", "window": mapping.id, "servicePID": getpid()])
                    outcome = "live"
                    return live
                }
                try sharing?.checkAvailable()
                try RequestDiagnostics.checkObservationBudget()
                diagnose(["kind": "window_capture_once", "window": mapping.id, "servicePID": getpid()])
                let pixels = try await ScreenCaptureReply.image(
                    contentFilter: SCContentFilter(desktopIndependentWindow: window), configuration: configuration)
                outcome = "ok"
                return WindowPixels(pixels)
            })
            outcome = "ok"
        }
        return image
    }

    private func finishWindowImage(
        png: String, mapping: WindowMapping, interval: CaptureInterval, windowState: CapturedImage.WindowState,
        pixelSource: CapturedImage.PixelSource? = nil, windowFrame: String? = nil
    ) throws -> (image: CapturedImage, window: WindowMapping) {
        try RequestDiagnostics.checkCancellation()
        try observation.validate(mapping)
        return (
            CapturedImage(png: png, width: mapping.width, height: mapping.height, interval: interval,
                          windowState: windowState, pixelSource: pixelSource, windowFrame: windowFrame),
            mapping
        )
    }

    private func finishWindowImage(
        _ pixels: WindowPixels, mapping: WindowMapping, interval: CaptureInterval, windowState: CapturedImage.WindowState
    ) throws -> (image: CapturedImage, window: WindowMapping) {
        let image = pixels.image
        try RequestDiagnostics.checkCancellation()
        do {
            let metric = RequestDiagnostics.metrics?.start(.captureIdentityValidation)
            defer { metric?.end() }
            try observation.validate(mapping)
        }
        guard image.width == mapping.width, image.height == mapping.height else {
            throw DriverError("unexpected window screenshot dimensions")
        }
        try RequestDiagnostics.checkCancellation()
        try Self.requireVisiblePixels(image)
        let result: String
        do {
            // Includes ImageIO PNG finalization and its wire base64 conversion.
            let metric = RequestDiagnostics.metrics?.start(.capturePNGEncoding)
            defer { metric?.end() }
            try RequestDiagnostics.checkCancellation()
            result = try pixels.encodePNG()
        }
        // Completed pixels and their validated identity can be published during
        // the request's finalization reserve without starting another capture.
        try RequestDiagnostics.checkCancellation()
        return (
            CapturedImage(
                png: result, width: image.width, height: image.height, interval: interval,
                windowState: windowState, pixelSource: pixels.pixelSource(mapping)),
            mapping
        )
    }

}
