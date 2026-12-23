// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreImage
import CoreMedia
@preconcurrency import ScreenCaptureKit

/// Frames and display bounds are in Quartz desktop points. Only the bounded output uses pixels.
struct ApplicationPreviewLayout: Equatable {
    struct Display {
        let id: CGDirectDisplayID
        let frame: CGRect
        let scale: CGFloat
    }
    struct Tile: Equatable {
        let display: CGDirectDisplayID
        let source: CGRect       // ScreenCaptureKit, top-left of this display
        let destination: CGRect  // Core Image, bottom-left of the output
    }
    let size: CGSize
    let tiles: [Tile]

    init?(windows: [CGRect], displays: [Display], maxDimension: Int) {
        let regions = displays.compactMap { display -> (Display, CGRect)? in
            let visible = windows.reduce(CGRect.null) { $0.union($1.intersection(display.frame)) }
            return visible.isEmpty ? nil : (display, visible)
        }
        let bounds = regions.reduce(CGRect.null) { $0.union($1.1) }
        guard !bounds.isEmpty else { return nil }
        let density = maxDimension > 800 ? regions.map { $0.0.scale }.max() ?? 1 : 1
        let scale = min(density, CGFloat(maxDimension) / max(bounds.width, bounds.height))
        func pixels(_ points: CGFloat) -> CGFloat { (points * scale).rounded() }
        size = CGSize(width: max(1, pixels(bounds.width)), height: max(1, pixels(bounds.height)))
        tiles = regions.compactMap { display, rect in
            let left = pixels(rect.minX - bounds.minX), bottom = pixels(bounds.maxY - rect.maxY)
            let right = pixels(rect.maxX - bounds.minX), top = pixels(bounds.maxY - rect.minY)
            guard right > left, top > bottom else { return nil }
            return Tile(display: display.id, source: rect.offsetBy(dx: -display.frame.minX, dy: -display.frame.minY),
                        destination: CGRect(x: left, y: bottom, width: right - left, height: top - bottom))
        }
    }
}

struct ApplicationPreviewTarget: Equatable {
    enum Change { case none, updateFilter, replaceStreams }

    let layout: ApplicationPreviewLayout?
    let members: [CGWindowID: NativeProcessIdentity]

    func change(from previous: Self?, interrupted: Bool) -> Change {
        if interrupted || layout != previous?.layout { return .replaceStreams }
        // Starting capture can itself make a temporary window appear inside the viewport.
        // Restarting for that window would make it disappear and immediately trigger another restart.
        guard let layout, members != previous?.members else { return .none }
        // A multi-display canvas needs a coherent first frame from every tile.
        return layout.tiles.count == 1 ? .updateFilter : .replaceStreams
    }
}

/// One application-only stream per occupied display. WindowServer composites the actual z-order,
/// including occluded windows. The streams survive changes of keyboard focus or SDK window target.
@MainActor final class ApplicationPreviewCapture {
    private let output: PreviewFrames
    private let lifetimes: PreviewStreamLifetimes
    private let maxDimension: Int
    private var streams = [(stream: SCStream, sink: ApplicationPreviewScreen)]()
    private var canvas: ApplicationPreviewCanvas?
    private var applied: ApplicationPreviewTarget?
    private var interrupted = false

    init(output: PreviewFrames, maxDimension: Int, lifetimes: PreviewStreamLifetimes) {
        self.lifetimes = lifetimes
        self.output = output
        self.maxDimension = maxDimension
    }

    func stop() {
        if let canvas {
            output.queue.async { canvas.active = false }
            self.canvas = nil
        }
        for (stream, sink) in streams {
            try? stream.removeStreamOutput(sink, type: .screen)
            lifetimes.stop(stream)
        }
        streams.removeAll()
        applied = nil
        interrupted = false
    }

    func follow(_ app: NSRunningApplication) async {
        var observed: ApplicationPreviewTarget?
        var retries = 0
        var delay = 400
        defer { stop() }
        while !Task.isCancelled && !app.isTerminated {
            guard CGPreflightScreenCaptureAccess() else {
                output.queue.async { [output] in output.applicationDelivery.offer(.blank, pixels: nil) }
                return
            }
            if let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
                as? [[String: Any]] {
                let windows = NativeWindows.catalogue(rows, owner: app)
                let identities = Dictionary(uniqueKeysWithValues: windows.map { ($0.mapping.id, $0.process) })
                let displays = NSScreen.screens.compactMap { screen -> ApplicationPreviewLayout.Display? in
                    guard let id = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? CGDirectDisplayID
                    else { return nil }
                    return .init(id: id, frame: CGDisplayBounds(id), scale: screen.backingScaleFactor)
                }
                let layout = ApplicationPreviewLayout(windows: windows.map(\.mapping.frame), displays: displays,
                                                      maxDimension: maxDimension)
                let target = ApplicationPreviewTarget(layout: layout, members: identities)
                // WindowServer can report a popup before ScreenCaptureKit lists it. Check
                // again on the next two ticks without polling forever for unshareable windows.
                let changed = observed != target || interrupted
                if changed || (layout != nil && applied != target && retries > 0) {
                    do {
                        if let layout { try await apply(layout, members: identities, app: app) }
                        else { stop() }
                        delay = 400
                        retries = changed ? 2 : retries - 1
                        observed = target
                    } catch {
                        stop()
                        observed = nil
                        delay = min(delay * 2, 4000)
                        if WindowSharing.isUserStop(error as NSError) {
                            output.captureStopped(error)
                            return
                        }
                    }
                }
            }
            do { try await Task.sleep(for: .milliseconds(delay)) } catch { return }
        }
    }

    private func apply(_ layout: ApplicationPreviewLayout, members: [CGWindowID: NativeProcessIdentity],
                       app: NSRunningApplication) async throws {
        let content = try await ScreenCaptureReply.catalogue(true, onScreenWindowsOnly: true)
        try Task.checkCancellation()
        guard !app.isTerminated else { throw CancellationError() }
        // The application filter can combine separately launched instances of the same bundle.
        // Restrict the compositor to the windows of the observed process lifetimes.
        let windows = content.windows.filter { window in
            guard let owner = members[window.windowID], owner.pid == window.owningApplication?.processID
            else { return false }
            return NativeProcessIdentity.read(owner.pid) == owner
        }
        guard !windows.isEmpty else { throw CancellationError() }
        let ids = windows.map(\.windowID)
        let selection = Set(ids)
        let verified = ApplicationPreviewTarget(layout: layout, members: members.filter { selection.contains($0.key) })
        let change = verified.change(from: applied, interrupted: interrupted)
        guard change != .none else { return }
        let filters = try layout.tiles.map { tile in
            guard let display = content.displays.first(where: { $0.displayID == tile.display })
            else { throw CancellationError() }
            let filter = SCContentFilter(display: display, including: windows)
            if #available(macOS 14.2, *) { filter.includeMenuBar = false }
            return filter
        }
        if change == .updateFilter, let canvas, let entry = streams.first, let filter = filters.first {
            output.queue.async { canvas.replaceWindows(ids) }
            try await ScreenCaptureReply.update(entry.stream, filter: filter)
            try Task.checkCancellation()
        } else {
            stop()
            let canvas = ApplicationPreviewCanvas(layout: layout, output: output, windows: ids)
            self.canvas = canvas
            try await start(canvas, filters: filters)
        }
        applied = verified
    }

    private func start(_ canvas: ApplicationPreviewCanvas, filters: [SCContentFilter]) async throws {
        for (index, filter) in filters.enumerated() {
            let tile = canvas.layout.tiles[index]
            let config = SCStreamConfiguration()
            config.sourceRect = tile.source
            config.width = Int(tile.destination.width)
            config.height = Int(tile.destination.height)
            config.minimumFrameInterval = CMTime(value: 1, timescale: 8)
            config.queueDepth = 3
            config.showsCursor = false
            config.capturesAudio = false
            config.ignoreShadowsDisplay = true
            if #available(macOS 14.2, *) { config.includeChildWindows = false }
            let sink = ApplicationPreviewScreen(canvas: canvas, index: index) { [weak self] stream, error in
                Task { @MainActor in
                    guard let self else { return }
                    self.lifetimes.ended(stream)
                    guard self.streams.contains(where: { $0.stream === stream }) else { return }
                    if WindowSharing.isUserStop(error as NSError) { self.output.captureStopped(error) }
                    else { self.interrupted = true }
                }
            }
            let stream = SCStream(filter: filter, configuration: config, delegate: sink)
            try stream.addStreamOutput(sink, type: .screen, sampleHandlerQueue: output.queue)
            streams.append((stream, sink))
            try await lifetimes.start(stream)
            if Task.isCancelled {
                lifetimes.stop(stream)
                throw CancellationError()
            }
        }
    }
}

/// All tiles deliver on the same media queue. Encoding coalesces frames independently of SDK calls.
private final class ApplicationPreviewCanvas: @unchecked Sendable {
    var active = true  // Accessed on the serial media queue.
    let layout: ApplicationPreviewLayout
    let output: PreviewFrames
    private var windows: [CGWindowID]
    private var images = [Int: CIImage]()
    private var sampled = Set<Int>()
    private var opacities = [Int: [CGWindowID: Double]]()

    init(layout: ApplicationPreviewLayout, output: PreviewFrames, windows: [CGWindowID]) {
        self.windows = windows
        self.layout = layout
        self.output = output
    }

    func replaceWindows(_ ids: [CGWindowID]) {
        windows = ids
        images.removeAll()
        sampled.removeAll()
        opacities.removeAll()
    }

    private func hasVisibleContent(on index: Int) -> Bool {
        guard let rows = WindowServerInfo.descriptions(windows) else { return true }
        var current = [CGWindowID: Double]()
        for row in rows {
            guard let id = row[kCGWindowNumber as String] as? CGWindowID,
                  row[kCGWindowIsOnscreen as String] as? Bool == true else { continue }
            current[id] = (row[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1
        }
        if current.isEmpty {
            return WindowServerInfo.onScreenWindows().map { !$0.isDisjoint(with: windows) } ?? true
        }
        let previous = opacities.updateValue(current, forKey: index) ?? [:]
        // WindowServer animates orderOut before removing the window. Keep the last visible
        // frame while every source is fading. A window at any steady opacity still updates.
        return current.contains { id, alpha in alpha > 0 && alpha >= previous[id, default: 0] }
    }

    func receive(_ sample: CMSampleBuffer, index: Int) {
        guard active, let info = (CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false)
                          as? [[SCStreamFrameInfo: Any]])?.first,
              let status = info[.status] as? Int else { return }
        if status == SCFrameStatus.complete.rawValue, sample.isValid, let pixels = sample.imageBuffer {
            guard hasVisibleContent(on: index) else { return }
            let rect = layout.tiles[index].destination
            images[index] = CIImage(cvPixelBuffer: pixels).cropped(to: CGRect(origin: .zero, size: rect.size))
                .transformed(by: CGAffineTransform(translationX: rect.minX, y: rect.minY))
        } else if status == SCFrameStatus.blank.rawValue || status == SCFrameStatus.suspended.rawValue {
            images.removeValue(forKey: index)
        } else { return }
        sampled.insert(index)
        guard sampled.count == layout.tiles.count, !images.isEmpty else { return }
        let background = CIImage(color: .black).cropped(to: CGRect(origin: .zero, size: layout.size))
        let image = images.values.reduce(background) { $1.composited(over: $0) }
        output.applicationDelivery.offer(.complete, pixels: image)
    }
}

private final class ApplicationPreviewScreen: NSObject, SCStreamOutput, SCStreamDelegate {
    let canvas: ApplicationPreviewCanvas
    let index: Int
    let stopped: @Sendable (SCStream, Error) -> Void

    init(canvas: ApplicationPreviewCanvas, index: Int, stopped: @escaping @Sendable (SCStream, Error) -> Void) {
        self.canvas = canvas
        self.index = index
        self.stopped = stopped
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        if type == .screen { canvas.receive(sample, index: index) }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) { stopped(stream, error) }
}
