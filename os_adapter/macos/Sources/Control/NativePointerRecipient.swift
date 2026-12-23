// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One gesture's event destination, separate from its displayed/semantic host.
/// Optional AX point evidence improves an already admitted window transport.
/// A known remote content boundary must resolve before dispatch. Once a service
/// is selected, new events validate it; a release never searches or retargets.
@MainActor struct NativePointerRecipient {
    typealias Endpoint = NativeEventEndpoint.Candidate<AXUIElement>
    typealias ForegroundDragSample = () async throws -> (
        mapping: WindowGeometry.WindowMapping, point: CGPoint, hit: NativeInputWindowHit
    )
    enum CapturedPositionPhase: Equatable {
        case beforePositioning
        case afterPositioning(confirmLocalScrollViewport: Bool)
    }
    private enum Source: String {
        case applicationPoint, retainedElement, retainedHostingView, preparedSystemWidePoint, systemWidePoint
    }
    struct IncompatibleBackgroundDragEndpoint: ClassifiedFailure, CustomStringConvertible {
        let code = FailureCode.inputUnavailable
        let description = "the background drag hit has an incompatible remote event receiver"
    }
    private enum HostEvidence {
        case unconfirmed, confirmed
        case noClickHit(window: AXUIElement?)
        case localClickHit(AXUIElement)
        case positioningOnly(element: AXUIElement, pid: pid_t)
        case siblingDocument(element: AXUIElement, pid: pid_t)

        var isConfirmed: Bool {
            if case .confirmed = self { return true }
            return false
        }
    }
    enum CatalogueAddress {
        case present(NativeInputWindowQuery.CatalogueWindow), absent, unavailable

        var window: NativeInputWindowQuery.CatalogueWindow? {
            if case .present(let window) = self { return window }
            return nil
        }

        func permitsRelease(to window: WindowGeometry.WindowMapping, previouslyPublic: Bool) -> Bool {
            switch self {
            case .present(let row): return row.id == window.id && row.pid == window.pid
            // A complete WindowServer lookup can end a previously listed address.
            // A service device known only through its AX window need never appear there.
            case .absent: return !previouslyPublic
            case .unavailable: return true
            }
        }
    }
    @MainActor struct Queries {
        var hit: @MainActor (pid_t, CGPoint) -> AXUIElement? = { pid, point in
            NativeInputWindowQuery.pointHit(at: point, application: pid).element
        }
        var serviceHit: @MainActor (pid_t, CGPoint, TimeInterval) throws -> AXUIElement? = { pid, point, deadline in
            let root = AXUIElementCreateApplication(pid)
            return try AXMessaging.read(root, until: deadline) {
                NativeInputWindowQuery.pointHit(at: point, in: root).element
            }
        }
        var systemHit: @MainActor (CGPoint) -> AXUIElement? = { NativeInputWindowQuery.pointHit(at: $0).element }
        var actualPID: @MainActor (AXUIElement) -> pid_t? = BackgroundEvents.accessibilityProcessID
        var role: @MainActor (AXUIElement) -> String? = { AXAccess.read($0, kAXRoleAttribute).value as? String }
        var belongs: @MainActor (AXUIElement, AXUIElement?, WindowGeometry.WindowMapping) -> Bool = {
            NativePointerRecipient.belongs($0, to: $1, host: $2)
        }
        var process: @MainActor (pid_t) -> NativeProcessIdentity? = NativeProcessIdentity.read
        var windowID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
        var documentWindow: @MainActor (AXUIElement, pid_t) -> AXUIElement? = { element, pid in
            guard let window = WindowGeometry.owningWindow(element, pid: pid),
                AXAccess.read(window, kAXRoleAttribute).value as? String == kAXWindowRole,
                let parent = AXAccess.element(window, kAXParentAttribute),
                CFEqual(parent, AXUIElementCreateApplication(pid))
            else { return nil }
            return window
        }
        var serviceReads: @MainActor (TimeInterval) -> NativeHostedPointerContent.Reads = { .init(deadline: $0) }
        var hostedContent: @MainActor (AXUIElement, CGPoint, pid_t, TimeInterval) throws -> [NativeHostedPointerContent.Hit] = NativeHostedPointerContent.find

        func coarseHostContent(
            _ hit: AXUIElement, in window: AXUIElement, host: WindowGeometry.WindowMapping, at point: CGPoint,
            scrollViewports: Bool = false
        ) throws -> (contents: [NativeHostedPointerContent.Hit], sampledRole: String?) {
            let until = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.2)
            let reads = serviceReads(until)
            let sampledRole: String?
            if !CFEqual(hit, window) {
                // Qualification, the parent path and the hosted search share one
                // allowance. Retain this hit's role only in the current query.
                sampledRole = try reads.read(hit) { role(hit) }
                guard sampledRole == kAXGroupRole else { return ([], sampledRole) }
                let inWindow = RequestDiagnostics.$deadline.withValue(until) { belongs(hit, window, host) }
                try RequestDiagnostics.checkCancellation()
                guard inWindow else { return ([], nil) }
            } else if scrollViewports {
                sampledRole = try reads.value(hit, kAXRoleAttribute) as? String
            } else { sampledRole = nil }
            if scrollViewports {
                guard let sampledRole else { return ([], nil) }
                let hits = try NativeHostedPointerContent.find(
                    hit, at: point, presenter: host.pid, using: reads, scrollViewports: true, rootRole: sampledRole)
                return (hits, sampledRole)
            }
            return (try hostedContent(hit, point, host.pid, until), nil)
        }

        var endpoint: @MainActor (AXUIElement) throws -> Endpoint? = NativeEventEndpoint.read
        var webArea: @MainActor (AXUIElement, WindowGeometry.WindowMapping, pid_t) -> AXUIElement? = {
            BackgroundEvents.hostedWebArea($0, in: $1, actual: $2)
        }
        var catalogue: @MainActor (CGWindowID) -> CatalogueAddress = { id in
            switch WindowServerInfo.read(id) {
            case .present(let row): return NativeInputWindowQuery.catalogueWindow(row).map(CatalogueAddress.present) ?? .unavailable
            case .absent: return .absent
            case .unavailable: return .unavailable
            }
        }
    }
    private struct Remote {
        let element: AXUIElement
        let nativeHost: AXUIElement?
        let host: WindowGeometry.WindowMapping
        let hostProcess: NativeProcessIdentity
        let elementProcess: NativeProcessIdentity
        let endpoint: Endpoint
        let allowsServiceWindowGeometry: Bool
        let publicWindowAtResolution: Bool
        let process: NativeProcessIdentity
    }
    let presenter: pid_t
    private(set) var eventWindow: WindowGeometry.WindowMapping
    private let remote: Remote?
    private var sheetControl: NativeHostedPointerContent.SheetControl?
    private var hostedScrollRoot: AXUIElement?
    private(set) var forwardedWebArea: (element: AXUIElement, pid: pid_t)?
    private(set) var localDragHit: AXUIElement?
    private var hostEvidence = HostEvidence.unconfirmed
    private var foregroundDragHostProcess: NativeProcessIdentity?
    var isRemote: Bool { remote != nil }

    static func withdrawnClickSurface(
        _ host: WindowGeometry.WindowMapping, window: AXUIElement?, declaredWindow: CGWindowID?
    ) throws -> String? {
        // Covered windows are still on screen. Do not query their AX catalogue.
        let onScreen = WindowServerInfo.onScreenWindows()?.contains(host.id)
        if onScreen == true { return nil }
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.05)
        let root = AXUIElementCreateApplication(host.pid)
        // The target's AXHidden can change while NSRunningApplication still
        // reports false for a process whose activity was prepared locally.
        if NSRunningApplication(processIdentifier: host.pid)?.isHidden == true { return "the application is hidden" }
        let hidden = try AXMessaging.read(root, until: deadline) { AXAccess.read(root, kAXHiddenAttribute).value as? Bool }
        if hidden == true { return "the application is hidden" }
        guard let window else { return nil }
        guard let minimized = try AXMessaging.read(window, until: deadline, { AXAccess.read(window, kAXMinimizedAttribute) })
        else { return nil }
        if minimized.value as? Bool == true { return "the window is minimized" }
        // A window that never belonged to AXWindows cannot have been
        // withdrawn from it. Keep its independent visual binding.
        guard onScreen == false, declaredWindow == host.id else { return nil }
        guard let declared = try AXMessaging.read(root, until: deadline, { AXAccess.read(root, kAXWindowsAttribute) })
        else { return nil }
        do {
            try WindowCaptureDeclaration.requireCurrent(host.id, target: window, onScreen: false, hidden: false,
                                                       readWindows: { declared }, readMinimized: { minimized })
        } catch let error as DriverError where error.code == .observationIncomplete {
            return "the original offscreen window is no longer declared by the application"
        }
        return nil
    }

    func matchesService(_ other: Self) -> Bool {
        guard let remote, let candidate = other.remote else { return false }
        return sameServiceWindow(other) && remote.elementProcess == candidate.elementProcess
            && CFEqual(remote.element, candidate.element)
    }

    private func sameServiceWindow(_ other: Self) -> Bool {
        guard let remote, let candidate = other.remote else { return false }
        return presenter == other.presenter && eventWindow.id == other.eventWindow.id && remote.process == candidate.process
    }

    struct FileAtPress {
        let element: AXUIElement
        let url: URL

        @MainActor func check(using query: Queries = .init()) throws {
            let reads = query.serviceReads(min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.15))
            guard let current = try reads.value(element, kAXURLAttribute) as? URL else {
                throw DriverError("the original file at the click point cannot be confirmed", code: .observationIncomplete)
            }
            guard current == url else { throw DriverError("the file at the original click point changed", code: .staleTarget) }
        }
    }

    var fileAtPress: FileAtPress? {
        guard let url = sheetControl?.fileURL, let remote else { return nil }
        return FileAtPress(element: remote.element, url: url)
    }

    enum PreparedClick {
        case row(NativePointerRecipient), sheetControl(NativePointerRecipient)
        case restoredLocalRow(row: AXUIElement, window: AXUIElement)

        var serviceRecipient: NativePointerRecipient? {
            switch self {
            case .row(let original), .sheetControl(let original): return original
            case .restoredLocalRow: return nil
            }
        }

        @MainActor var presentationSource: (element: AXUIElement, process: NativeProcessIdentity)? {
            serviceRecipient?.remote.map { ($0.element, $0.elementProcess) }
        }

        @MainActor @discardableResult func recheck(
            _ current: NativePointerRecipient, host: WindowGeometry.WindowMapping, at point: CGPoint,
            capturedPointJustResolved: Bool = false, using query: Queries = .init()
        ) throws -> FileAtPress? {
            switch self {
            case .restoredLocalRow(let row, let window):
                guard !current.isRemote, current.eventWindow.id == host.id, current.eventWindow.pid == host.pid else {
                    throw DriverError("the row's event window changed after foreground restoration", code: .staleTarget)
                }
                guard let hit = query.hit(host.pid, point) else {
                    throw DriverError("no current hit for the original row after foreground restoration", code: .observationIncomplete)
                }
                guard let liveRow = NativeRowClickReceiver.row(for: hit, in: window, pid: host.pid), CFEqual(liveRow, row) else {
                    throw NativePreparationUnavailable(description: "the original row no longer has a confirmed hit after foreground restoration")
                }
                // A directed click can make this window key on mouseDown. Row
                // selection still needs local application activity at the press.
                let application = AXUIElementCreateApplication(host.pid)
                guard AXAccess.read(application, kAXFrontmostAttribute).value as? Bool == true else {
                    throw NativePreparationUnavailable(description: "local row activity is unconfirmed after foreground restoration")
                }
            case .row(let original):
                try current.recheckPreparedServiceRow(original, host: host, at: point, using: query)
            case .sheetControl(let original):
                let file = original.sheetControl?.fileURL
                guard let sheet = original.remote?.nativeHost,
                    (file == nil ? current.matchesService(original) : current.sameServiceWindow(original)),
                    query.role(sheet) == kAXSheetRole
                else { throw DriverError("the original sheet control no longer owns the click point",
                                         code: file == nil ? .inputUnavailable : .observationIncomplete) }
                let next = try capturedPointJustResolved && file != nil ? current : original.resolvePressPoint {
                    try NativePointerRecipient.resolve(host, nativeWindow: sheet, element: nil, at: point,
                                                       using: query, singleLeftClick: true)
                }
                if let file {
                    return try original.confirmFile(file, at: next, using: query)
                } else if !next.matchesService(original) {
                    throw DriverError("the original sheet control no longer owns the click point", code: .inputUnavailable)
                }
            }
            return nil
        }
    }

    static func clickNeedingHostActivity(
        hit: AXUIElement, hitRole: String?, bound: AXUIElement?, retained: Self?, root: AXUIElement,
        host: WindowGeometry.WindowMapping, at point: CGPoint, using query: Queries = .init()
    ) throws -> PreparedClick? {
        if let row = try selectableServiceRow(hit: hit, hitRole: hitRole, bound: bound, retained: retained,
                                              root: root, host: host, at: point, using: query) { return .row(row) }
        guard query.role(root) == kAXSheetRole else { return nil }
        do {
            var candidate = try resolve(host, nativeWindow: root, element: nil, at: point, using: query, singleLeftClick: true)
            guard let remote = candidate.remote, remote.elementProcess == remote.process,
                  bound.map({ CFEqual($0, remote.element) }) ?? true,
                  retained.map(candidate.matchesService) ?? true else { return nil }
            if candidate.sheetControl == nil {
                let reads = query.serviceReads(min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.15))
                let role = try reads.value(remote.element, kAXRoleAttribute) as? String
                candidate.sheetControl = try NativeHostedPointerContent.sheetPointerControl(remote.element, role: role, using: reads)
            }
            guard candidate.sheetControl != nil else { return nil }
            return .sheetControl(candidate)
        } catch let error as DriverError where error.code == .inputUnavailable || error.code == .staleTarget {
            try RequestDiagnostics.checkCancellation()
            return nil
        }
    }

    /// A live service window can contain the requested row, its switch and
    /// neighboring rows. Use the row originally resolved for this click when
    /// qualifying a host preparation and when checking its first business press.
    func confirmsSelectableServiceRow(
        host: WindowGeometry.WindowMapping, at point: CGPoint, bound: AXUIElement? = nil, until deadline: TimeInterval,
        using query: Queries = .init()
    ) throws -> Bool {
        guard let row = remote?.element, bound.map({ CFEqual($0, row) }) ?? true else { return false }
        let until = min(deadline, RequestDiagnostics.deadline ?? .infinity)
        let reads = query.serviceReads(until)
        guard try reads.value(row, kAXSelectedAttribute) is Bool,
              let parent = try reads.value(row, kAXParentAttribute), CFGetTypeID(parent) == AXUIElementGetTypeID(),
              let role = try reads.value(unsafeDowncast(parent, to: AXUIElement.self), kAXRoleAttribute) as? String,
              [kAXTableRole, kAXOutlineRole, kAXListRole].contains(role) else { return false }
        return try ownsRowPoint(host: host, at: point, reads: reads, using: query)
    }

    /// Once prepared, the original row must still own the physical hit.
    /// An unavailable or changing selection value cannot redirect a mouse press.
    private func ownsRowPoint(
        host: WindowGeometry.WindowMapping, at point: CGPoint, reads: NativeHostedPointerContent.Reads, using query: Queries
    ) throws -> Bool {
        guard let remote, let root = remote.nativeHost, remote.elementProcess == remote.process,
              host.pid == remote.host.pid, host.id == remote.host.id, host.frame.contains(point),
              try reads.value(remote.element, kAXRoleAttribute) as? String == kAXRowRole,
              let direct = try query.serviceHit(remote.process.pid, point, reads.deadline),
              try reads.read(direct, { query.actualPID(direct) }) == remote.process.pid,
              try reads.read(direct, { query.windowID(direct) }) == eventWindow.id else { return false }
        do {
            return try confirmedContentHit(direct, target: remote.element, root: root, host: host, point: point,
                                           reads: reads, using: query) != nil
        } catch let error as DriverError where error.code == .inputUnavailable {
            try RequestDiagnostics.checkCancellation()
            return false
        }
    }

    static func selectableServiceRow(
        hit: AXUIElement, hitRole: String?, bound: AXUIElement?, retained: Self?, root: AXUIElement, host: WindowGeometry.WindowMapping,
        at point: CGPoint, using query: Queries = .init()
    ) throws -> Self? {
        let until = min(ProcessInfo.processInfo.systemUptime + 0.15, RequestDiagnostics.deadline ?? .infinity)
        let reads = query.serviceReads(until)
        do {
            let candidate: Self
            if let retained {
                guard retained.isRemote else { return nil }
                _ = try retained.validate(host: host, pressPoint: point, using: query)
                candidate = retained
            } else {
                switch hitRole {
                case kAXGroupRole:
                    guard try reads.value(hit, kAXSubroleAttribute) as? String == "AXHostingView",
                          try reads.read(hit, { query.actualPID(hit) }) == host.pid else { return nil }
                case kAXRowRole:
                    guard let owner = try reads.read(hit, { query.actualPID(hit) }), owner != host.pid else { return nil }
                default: return nil
                }
                candidate = try resolve(host, nativeWindow: root, element: bound, at: point, using: query,
                                        singleLeftClick: true)
            }
            guard try candidate.confirmsSelectableServiceRow(host: host, at: point, bound: bound, until: until, using: query)
            else { return nil }
            return candidate
        } catch let error as DriverError where error.code == .inputUnavailable || error.code == .staleTarget {
            try RequestDiagnostics.checkCancellation()
            return nil
        }
    }

    func recheckPreparedServiceRow(
        _ original: Self, host: WindowGeometry.WindowMapping, at point: CGPoint, using query: Queries = .init()
    ) throws {
        let until = min(ProcessInfo.processInfo.systemUptime + 0.15, RequestDiagnostics.deadline ?? .infinity)
        guard let previous = original.remote, let current = remote, previous.hostProcess == current.hostProcess,
              previous.process == current.process, eventWindow.id == original.eventWindow.id,
              previous.endpoint.kind == current.endpoint.kind,
              try original.ownsRowPoint(host: host, at: point, reads: query.serviceReads(until), using: query) else {
            throw DriverError("the original service row no longer owns the click point after application preparation",
                              code: .inputUnavailable)
        }
    }

    /// AX proxy public PIDs can differ along an authentic remote view chain.
    /// Prove the retained host through its real parents, not PID equality or
    /// keyboard focus. Do not search unrelated descendants to guess a receiver.
    static func belongs(
        _ element: AXUIElement, to nativeHost: AXUIElement?, host: WindowGeometry.WindowMapping,
        parent: @MainActor (AXUIElement) -> AXUIElement? = { AXAccess.element($0, kAXParentAttribute) },
        nativeID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID,
        publicPID: @MainActor (AXUIElement) -> pid_t? = {
            var pid: pid_t = 0
            return AXUIElementGetPid($0, &pid) == .success ? pid : nil
        },
        role: @MainActor (AXUIElement) -> String? = { AXAccess.read($0, kAXRoleAttribute).value as? String },
        configureTimeout: (AXUIElement, Float) -> AXError = AXMessaging.configure
    ) -> Bool {
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.2)
        func read<T>(_ node: AXUIElement, _ query: (AXUIElement) -> T?) -> T? {
            try? AXMessaging.read(node, until: deadline, configureTimeout: configureTimeout) { query(node) }
        }
        var current: AXUIElement? = element, seen = [AXUIElement]()
        while let node = current, seen.count < 32, ProcessInfo.processInfo.systemUptime < deadline {
            guard !seen.contains(where: { CFEqual($0, node) }) else { return false }
            if let nativeHost, CFEqual(node, nativeHost) { return true }
            if nativeHost == nil, read(node, nativeID) == host.id, read(node, publicPID) == host.pid {
                return true
            }
            seen.append(node)
            current = read(node, parent)
        }
        // A live window ancestor can still prove the captured host when
        // the provider uses a different proxy for that same native window.
        // Check it only after the cheap retained-proxy path fails.
        if nativeHost != nil {
            for node in seen.reversed() {
                guard ProcessInfo.processInfo.systemUptime < deadline else { break }
                if read(node, nativeID) == host.id, read(node, publicPID) == host.pid, read(node, role) == kAXWindowRole {
                    return true
                }
            }
        }
        return false
    }

    static func resolve(
        _ host: WindowGeometry.WindowMapping, nativeWindow: AXUIElement?, element: AXUIElement?, at point: CGPoint,
        foregroundHit: NativeInputWindowHit? = nil, capturedPositionPhase: CapturedPositionPhase? = nil,
        singleLeftClick: Bool = false, capturedWheel: Bool = false
    ) throws -> Self {
        try RequestDiagnostics.checkCancellation()
        let result = try resolve(
            host, nativeWindow: nativeWindow, element: element, at: point, foregroundHit: foregroundHit,
            using: Queries(), capturedPositionPhase: capturedPositionPhase, singleLeftClick: singleLeftClick, capturedWheel: capturedWheel)
        try RequestDiagnostics.checkCancellation()
        return result
    }

    static func resolveCapturedDrag(
        _ host: WindowGeometry.WindowMapping, nativeWindow: AXUIElement?, at point: CGPoint,
        foregroundHit: NativeInputWindowHit?, using query: Queries = .init(),
        sampleForeground: ForegroundDragSample? = nil
    ) async throws -> (recipient: Self, foregroundRecovered: Bool) {
        let originalForeground = foregroundHit.flatMap { $0.windowID == host.id ? $0 : nil }
        do {
            try RequestDiagnostics.checkCancellation()
            let recipient = try resolve(
                host, nativeWindow: nativeWindow, element: nil, at: point, foregroundHit: foregroundHit,
                using: query, capturedPositionPhase: .beforePositioning,
                checkBackgroundDragEndpoint: originalForeground != nil
                    || (sampleForeground != nil && foregroundHit == nil))
            try RequestDiagnostics.checkCancellation()
            return (recipient, false)
        } catch is IncompatibleBackgroundDragEndpoint {
            if let originalForeground {
                return (try capturedDragForegroundRecipient(
                    host, nativeWindow: nativeWindow, at: point, hit: originalForeground, using: query), true)
            }
            guard let sampleForeground else { throw IncompatibleBackgroundDragEndpoint() }
            try RequestDiagnostics.checkCancellation()
            let prepared = try await sampleForeground()
            return (try capturedDragForegroundRecipient(
                prepared.mapping, nativeWindow: nativeWindow, at: prepared.point, hit: prepared.hit, using: query), true)
        }
    }

    static func deliverWithCapturedDragRecovery(
        nativeWindow: AXUIElement?, using query: Queries = .init(), sampleForeground: ForegroundDragSample,
        hasUnsubmittedTrackingExit: () -> Bool = { false },
        deliver: (Self?) async throws -> Void
    ) async throws {
        do {
            try await deliver(nil)
        } catch let failure as IncompatibleBackgroundDragEndpoint {
            // The first route unwinds before this catch, but its tracking
            // enter can still be outstanding. Do not change window ownership
            // or restart preparation while that paired exit is unconfirmed.
            guard !hasUnsubmittedTrackingExit() else { throw failure }
            try RequestDiagnostics.checkCancellation()
            let prepared = try await sampleForeground()
            let recipient = try capturedDragForegroundRecipient(
                prepared.mapping, nativeWindow: nativeWindow, at: prepared.point, hit: prepared.hit, using: query)
            try await deliver(recipient)
        }
    }

    private static func capturedDragForegroundRecipient(
        _ host: WindowGeometry.WindowMapping, nativeWindow: AXUIElement?, at point: CGPoint,
        hit: NativeInputWindowHit, using query: Queries
    ) throws -> Self {
        try RequestDiagnostics.checkCancellation()
        guard hit.windowID == host.id, let element = hit.accessibilityElement ?? query.systemHit(point),
            let pid = query.actualPID(element), query.belongs(element, nativeWindow, host),
            let hostProcess = query.process(host.pid)
        else {
            throw DriverError("the foreground point did not confirm a receiver in the original drag window",
                              code: .inputUnavailable)
        }
        var recipient: Self
        if pid == host.pid {
            // Use the precise foreground hit. The app-wide query may still
            // describe the incompatible background endpoint we recovered from.
            recipient = Self(presenter: host.pid, eventWindow: host, remote: nil, hostEvidence: .confirmed)
        } else {
            guard query.process(pid) != nil else {
                throw DriverError("the foreground drag receiver process disappeared", code: .inputUnavailable)
            }
            recipient = try resolve(
                host, nativeWindow: nativeWindow, element: element, at: point,
                using: query, capturedPositionPhase: .beforePositioning)
            guard recipient.isRemote || recipient.hostEvidence.isConfirmed else {
                throw DriverError("the original foreground drag receiver became unknown", code: .inputUnavailable)
            }
        }
        try RequestDiagnostics.checkCancellation()
        recipient.foregroundDragHostProcess = hostProcess
        return recipient
    }

    func recheckCapturedForegroundDrag(
        _ host: WindowGeometry.WindowMapping, nativeWindow: AXUIElement?, at point: CGPoint,
        hit: NativeInputWindowHit, using query: Queries = .init()
    ) throws -> Self {
        let current = try Self.capturedDragForegroundRecipient(
            host, nativeWindow: nativeWindow, at: point, hit: hit, using: query)
        guard presenter == host.pid, (remote?.host.id ?? eventWindow.id) == host.id,
            let foregroundDragHostProcess, current.foregroundDragHostProcess == foregroundDragHostProcess,
            current.eventWindow.id == eventWindow.id, current.eventWindow.pid == eventWindow.pid,
            remote?.process == current.remote?.process, remote?.endpoint.kind == current.remote?.endpoint.kind
        else {
            throw DriverError("the original foreground drag receiver changed before dispatch", code: .inputUnavailable)
        }
        return current
    }

    enum ServiceHit {
        case foregroundGeometry(NativePointerRecipient)
        case exact(NativePointerRecipient)
        case passiveCell(NativePointerRecipient, AXUIElement)
        case otherControl(AXUIElement)
    }

    private func confirmedContentHit(
        _ direct: AXUIElement, target: AXUIElement, root: AXUIElement, host: WindowGeometry.WindowMapping, point: CGPoint,
        reads: NativeHostedPointerContent.Reads, using query: Queries
    ) throws -> ServiceHit? {
        let result: ServiceHit
        if CFEqual(direct, target) { result = .exact(self) }
        else {
            guard try NativeHostedPointerContent.passiveCell(direct, of: target, at: point, pid: eventWindow.pid, using: reads)
            else { return nil }
            result = .passiveCell(self, direct)
        }
        let visible = try query.hostedContent(root, point, host.pid, reads.deadline)
        try RequestDiagnostics.checkCancellation()
        guard reads.now() < reads.deadline, !visible.isEmpty, visible.allSatisfy({ CFEqual($0.element, target) })
        else { return nil }
        return result
    }

    /// The caller has located the original target below the coarse hit. For a
    /// background or offset window, confirm the actual control in both the
    /// presenter and the service. A shared event window cannot distinguish two controls.
    static func coarseServiceHit(
        _ hit: AXUIElement, target: AXUIElement, nativeWindow: AXUIElement,
        host: WindowGeometry.WindowMapping, point: CGPoint, foreground: Bool, singleLeftClick: Bool,
        until deadline: TimeInterval, using query: Queries = .init()
    ) throws -> ServiceHit? {
        guard foreground || (singleLeftClick && ProcessInfo.processInfo.systemUptime < deadline), host.frame.contains(point),
              let actual = query.actualPID(target), actual != host.pid else { return nil }
        try RequestDiagnostics.checkCancellation()
        do {
            let recipient = try resolve(host, nativeWindow: nativeWindow, element: target, at: point,
                                        using: query, singleLeftClick: singleLeftClick)
            guard recipient.isRemote, recipient.eventWindow.frame.contains(point) else { return nil }
            let geometryOnly: Bool
            if CFEqual(hit, nativeWindow) {
                guard query.actualPID(hit) == host.pid, query.windowID(hit) == host.id else { return nil }
                geometryOnly = true
            } else if query.actualPID(hit) == host.pid {
                guard singleLeftClick, query.role(hit) == kAXGroupRole, query.belongs(hit, nativeWindow, host) else { return nil }
                // A presenting group establishes ancestry, but never the control hit.
                geometryOnly = false
            } else {
                let ancestor = try resolve(host, nativeWindow: nativeWindow, element: hit, at: point,
                                           using: query, singleLeftClick: singleLeftClick)
                guard ancestor.isRemote, ancestor.eventWindow.id == recipient.eventWindow.id,
                    ancestor.remote?.process == recipient.remote?.process else { return nil }
                geometryOnly = true
            }
            let fallback: ServiceHit? = foreground && geometryOnly && recipient.eventWindow.frame == host.frame
                ? .foregroundGeometry(recipient) : nil
            let until = min(deadline, RequestDiagnostics.deadline ?? .infinity)
            guard singleLeftClick, ProcessInfo.processInfo.systemUptime < until,
                  let direct = try query.serviceHit(recipient.eventWindow.pid, point, until) else { return fallback }
            let reads = query.serviceReads(until)
            if try NativeHostedPointerContent.hitsOtherControl(direct, target: target, using: reads),
               try reads.read(direct, { query.actualPID(direct) }) == recipient.eventWindow.pid,
               try reads.read(direct, { query.windowID(direct) }) == recipient.eventWindow.id {
                // Preserve this contradiction in the point selector. Dropping
                // the candidate alone could re-admit the coarse host rectangle.
                return .otherControl(direct)
            }
            if let fallback { return fallback }
            return try recipient.confirmedContentHit(direct, target: target, root: nativeWindow, host: host, point: point,
                                                      reads: reads, using: query)
        } catch let error as DriverError where error.code == .inputUnavailable || error.code == .staleTarget {
            // This only withdraws the coarse geometry proof. An exact hit
            // or independent AX action can still qualify on its own evidence.
            try RequestDiagnostics.checkCancellation()
            return nil
        }
    }

    static func resolve(
        _ host: WindowGeometry.WindowMapping, nativeWindow: AXUIElement?, element: AXUIElement?, at point: CGPoint,
        foregroundHit: NativeInputWindowHit? = nil, using query: Queries, capturedPositionPhase: CapturedPositionPhase? = nil,
        checkBackgroundDragEndpoint: Bool = false, singleLeftClick: Bool = false, capturedWheel: Bool = false,
        observedForeignPID: pid_t? = nil, hostedScrollRoot: AXUIElement? = nil
    ) throws -> Self {
        let local = Self(presenter: host.pid, eventWindow: host, remote: nil)
        // A retained element is the receiver evidence even when the provider's
        // point query is coarse. A coordinate gets a new content hit after the
        // original window has been prepared, not another coarse host-only hit.
        var target = element
        var actual = observedForeignPID ?? element.flatMap(query.actualPID)
        var source: Source = element == nil ? .applicationPoint : .retainedElement
        if target == nil {
            let preparedHit = foregroundHit.flatMap { sampled -> AXUIElement? in
                guard sampled.windowID == host.id, let hit = sampled.accessibilityElement,
                    query.belongs(hit, nativeWindow, host) else { return nil }
                return hit
            }
            let preparedPID = preparedHit.flatMap(query.actualPID)
            if let preparedPID, preparedPID != host.pid {
                target = preparedHit
                actual = preparedPID
                source = .preparedSystemWidePoint
            } else {
                target = query.hit(host.pid, point)
                actual = target.flatMap(query.actualPID)
                if target == nil, let hostedScrollRoot, query.actualPID(hostedScrollRoot) == host.pid {
                    // A temporary gap in app-wide hit testing does not erase the original view.
                    // Search it again at this point; its previous viewport is never assumed live.
                    target = hostedScrollRoot
                    actual = host.pid
                    source = .retainedHostingView
                }
                // A coarse host hit must not erase a more precise remote
                // receiver already found through the application. System AX
                // only fills a content-addressing gap in this exact foreground
                // window; it never searches another application's descendants.
                if actual == nil || actual == host.pid {
                    if let preparedHit {
                        target = preparedHit
                        actual = preparedPID
                        source = .preparedSystemWidePoint
                    } else if let foregroundHit, foregroundHit.windowID == host.id, foregroundHit.accessibilityElement == nil,
                        let hit = query.systemHit(point), query.belongs(hit, nativeWindow, host)
                    {
                        target = hit
                        actual = query.actualPID(hit)
                        source = .systemWidePoint
                    }
                }
            }
        }
        func hostRoute(_ reason: String, hit: AXUIElement? = nil, sampledRole: String? = nil) -> Self {
            diagnose([
                "kind": "pointer_recipient_resolution", "presenterPID": host.pid, "hostWindow": host.id,
                "recipientPID": host.pid, "eventWindow": host.id, "source": source.rawValue, "resolution": reason
            ])
            var result = local
            result.localDragHit = hit
            if let capturedPositionPhase, let hit,
                confirmsCapturedLocalPoint(hit, nativeWindow: nativeWindow, host: host, phase: capturedPositionPhase,
                                           sampledRole: sampledRole, using: query)
            {
                result.hostEvidence = .confirmed
            } else if singleLeftClick, capturedPositionPhase == nil, let hit {
                // Retain identity only. A translated point which later names a
                // service checks this hit's current role and ancestry below.
                result.hostEvidence = .localClickHit(hit)
            }
            return result
        }
        // No content AX is an unknown source, not a new gate on visual-only
        // window transport. This does not claim that the host has consumed it.
        guard let target else {
            var route = hostRoute("windowTransportWithoutContentHit")
            if singleLeftClick { route.hostEvidence = .noClickHit(window: nativeWindow) }
            return route
        }
        // Keep the PID observed on this hit. A missing read at the remote
        // validation boundary cannot turn a proven service into the presenter.
        guard let actual else {
            if singleLeftClick, let id = query.windowID(target), id != 0, id != host.id,
               let row = query.catalogue(id).window, row.id == id, row.pid > 0, row.pid != host.pid,
               element != nil || query.belongs(target, nativeWindow, host) {
                throw DriverError("the original content names a separately owned window with no confirmed pointer receiver",
                                  code: .inputUnavailable)
            }
            return hostRoute("windowTransportWithUnknownContentProcess")
        }
        var sampledRole: String?
        if singleLeftClick || capturedWheel, element == nil, actual == host.pid, let nativeWindow {
            let sample = try query.coarseHostContent(
                target, in: nativeWindow, host: host, at: point, scrollViewports: capturedWheel)
            sampledRole = sample.sampledRole
            var selected: Self?
            for content in sample.contents {
                try RequestDiagnostics.checkCancellation()
                guard query.belongs(content.element, nativeWindow, host) else {
                    throw DriverError("hosted content moved outside the original window", code: .inputUnavailable)
                }
                var candidate = try resolve(host, nativeWindow: nativeWindow, element: content.element, at: point,
                                            using: query, singleLeftClick: singleLeftClick, capturedWheel: capturedWheel,
                                            observedForeignPID: content.observedForeignPID)
                candidate.sheetControl = content.sheetControl
                if let selected, selected.eventWindow.id != candidate.eventWindow.id
                    || selected.eventWindow.pid != candidate.eventWindow.pid || selected.isRemote != candidate.isRemote
                {
                    throw DriverError("overlapping content has different pointer receivers", code: .inputUnavailable)
                }
                if let selected, selected.sheetControl?.fileURL != candidate.sheetControl?.fileURL {
                    throw DriverError("overlapping sheet items do not identify one file at the click point", code: .observationIncomplete)
                }
                selected = candidate
            }
            if var selected {
                if capturedWheel, selected.isRemote { selected.hostedScrollRoot = target }
                return selected
            }
        }
        guard actual != host.pid else { return hostRoute("hostPointProcess", hit: target, sampledRole: sampledRole) }
        // A WebContent process may also be prohibited, while its host owns and
        // forwards NSEvents. Reuse the existing proven hosted-view boundary;
        // process activation policy alone cannot distinguish these routes.
        if let area = query.webArea(target, host, actual),
            KeyboardEventRoute.resolve(
                hostWindow: host.id, focusWindow: query.windowID(target),
                webAreaWindow: query.windowID(area), hasHostedWebArea: true) == .host
        {
            // The same-window forwarding proof identifies the host as the
            // recipient even when AX reports a non-control leaf at the point.
            var result = hostRoute("hostedWebForwarding")
            result.forwardedWebArea = (area, actual)
            if capturedPositionPhase != nil || singleLeftClick { result.hostEvidence = .confirmed }
            return result
        }
        // A positive foreign content PID is not the same as absent AX. Silently
        // using the host here loses clicks in system-hosted panels. Failure is
        // local to this directed mechanism and happens before any pointer event.
        let belongs = query.belongs(target, nativeWindow, host)
        if !belongs, source == .applicationPoint, let owner = query.documentWindow(target, host.pid),
            let id = query.windowID(owner), id != host.id, let sibling = query.catalogue(id).window,
            sibling.id == id, sibling.pid == host.pid, sibling.frame?.contains(point) == true
        {
            // The app-wide hit sampled the covering document. Its service is
            // unrelated to this coordinate in the originally addressed window.
            var result = hostRoute("applicationPointInSiblingWindow")
            if case .afterPositioning = capturedPositionPhase {
                result.hostEvidence = .siblingDocument(element: target, pid: actual)
            }
            return result
        }
        if !belongs, source == .applicationPoint, capturedPositionPhase == .beforePositioning {
            // An app-wide hit without a locating path must not prevent the
            // original native window from receiving its preparatory move.
            var position = hostRoute("originalWindowPositioningOnly")
            position.hostEvidence = .positioningOnly(element: target, pid: actual)
            return position
        }
        if !belongs, case .afterPositioning = capturedPositionPhase {
            // An unlocated app-wide content hit does not contradict the
            // existing recipient of this captured window.
            return hostRoute("unconfirmedForeignPoint")
        }
        guard belongs, let endpoint = try query.endpoint(target) else {
            throw DriverError("the remote pointer content has no resolved event receiver in its original window",
                              code: .inputUnavailable)
        }
        if checkBackgroundDragEndpoint, case .applicationPoint = source,
            endpoint.kind == .ordinaryApplication, endpoint.pid > 0,
            query.process(host.pid) != nil, query.process(actual) != nil, query.process(endpoint.pid) != nil
        {
            throw IncompatibleBackgroundDragEndpoint()
        }
        guard endpoint.kind == .prohibitedApplication, endpoint.pid != host.pid,
            let id = query.windowID(endpoint.element), id != 0, id != host.id,
            let hostProcess = query.process(host.pid), let elementProcess = query.process(actual),
            let process = query.process(endpoint.pid)
        else {
            throw DriverError("the remote pointer event receiver is not currently available", code: .inputUnavailable)
        }
        guard let row = try serviceMapping(endpoint, id: id, allowAX: singleLeftClick, using: query) else {
            throw DriverError("the remote pointer endpoint has no verified window geometry", code: .inputUnavailable)
        }
        var result = Self(
            presenter: host.pid, eventWindow: Self.mapping(row.geometry, imageBasis: host),
            remote: Remote(
                element: target, nativeHost: nativeWindow, host: host, hostProcess: hostProcess,
                elementProcess: elementProcess, endpoint: endpoint, allowsServiceWindowGeometry: singleLeftClick,
                publicWindowAtResolution: row.publiclyListed, process: process))
        let eventWindow = try result.validate(host: host, pressPoint: (singleLeftClick || capturedWheel) ? point : nil, using: query)
        result.eventWindow = eventWindow
        diagnose([
            "kind": "pointer_recipient_resolution", "presenterPID": host.pid, "hostWindow": host.id,
            "accessibilityPID": actual, "endpointPID": endpoint.pid,
            "recipientPID": eventWindow.pid, "eventWindow": eventWindow.id,
            "source": source.rawValue, "resolution": "remoteEndpoint",
            "hostFrame": [host.frame.minX, host.frame.minY, host.frame.width, host.frame.height],
            "eventFrame": [eventWindow.frame.minX, eventWindow.frame.minY, eventWindow.frame.width, eventWindow.frame.height]
        ])
        return result
    }

    private static func confirmsCapturedLocalPoint(
        _ hit: AXUIElement, nativeWindow: AXUIElement?, host: WindowGeometry.WindowMapping,
        phase: CapturedPositionPhase, sampledRole: String? = nil, using query: Queries
    ) -> Bool {
        // A failed optional read still has the independent lookup below.
        guard let role = sampledRole ?? query.role(hit) else { return false }
        let control = [kAXButtonRole, kAXCheckBoxRole, kAXRadioButtonRole, kAXTextFieldRole, kAXTextAreaRole,
                       kAXComboBoxRole, kAXSliderRole, kAXPopUpButtonRole, kAXMenuButtonRole, kAXMenuItemRole, "AXLink"]
            .contains(role)
        // A positioned wheel can confirm its own scroll viewport. Window
        // roots and generic containers do not identify a point recipient.
        let scrollViewport = phase == .afterPositioning(confirmLocalScrollViewport: true) && role == kAXScrollAreaRole
        return (control || scrollViewport) && query.belongs(hit, nativeWindow, host)
    }

    /// Refresh geometry by the same exact identity at selection and before down.
    /// A contradictory catalogue owner takes precedence even without bounds.
    private static func serviceMapping(
        _ endpoint: Endpoint, id: CGWindowID, allowAX: Bool, ownerError: FailureCode = .inputUnavailable, using query: Queries
    ) throws -> (geometry: NativeInputWindowHit.PublicWindow, publiclyListed: Bool)? {
        let listed = query.catalogue(id).window
        if let row = listed {
            guard row.id == id, row.pid == endpoint.pid else {
                throw DriverError("the remote pointer endpoint's window has a different identity or owner", code: ownerError)
            }
            if let mapped = row.mapping { return (mapped, true) }
        }
        guard allowAX else { return nil }
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.2)
        guard let frame = try NativeHostedPointerContent.serviceWindowFrame(
            of: endpoint.element, pid: endpoint.pid, id: id, using: query.serviceReads(deadline), nativeID: query.windowID)
        else { return nil }
        return (.init(id: id, pid: endpoint.pid, frame: frame), listed != nil)
    }

    private static func mapping(
        _ value: NativeInputWindowHit.PublicWindow, imageBasis host: WindowGeometry.WindowMapping
    ) -> WindowGeometry.WindowMapping {
        // Width/height describe the host's captured pixels; mouse addressing
        // consumes only the recipient's native frame. Never rebind a capture.
        .init(id: value.id, pid: value.pid, frame: value.frame, title: nil, width: host.width, height: host.height)
    }

    func validate(
        host: WindowGeometry.WindowMapping, continuingDrag: Bool = false, pressPoint: CGPoint? = nil,
        onServiceWindow: (Bool) -> Void = { _ in }
    ) throws -> WindowGeometry.WindowMapping {
        try RequestDiagnostics.checkCancellation()
        let result = try validate(host: host, continuingDrag: continuingDrag, pressPoint: pressPoint,
                                  using: Queries(), onServiceWindow: onServiceWindow)
        try RequestDiagnostics.checkCancellation()
        return result
    }

    /// A fresh native attempt could bind the same coordinates to another file.
    /// An unresolved point for a known file needs a new observation.
    private func resolvePressPoint(_ resolve: () throws -> Self) throws -> Self {
        do { return try resolve() }
        catch let error as DriverError where error.code == .inputUnavailable && sheetControl?.fileURL != nil {
            try RequestDiagnostics.checkCancellation()
            throw DriverError("the original file at the click point cannot be confirmed", code: .observationIncomplete)
        }
    }

    @discardableResult private func confirmFile(_ expected: URL, at current: Self, using query: Queries) throws -> FileAtPress {
        guard let previous = remote, let next = current.remote else {
            throw DriverError("the original file at the click point cannot be confirmed", code: .observationIncomplete)
        }
        guard sameServiceWindow(current), previous.hostProcess == next.hostProcess, previous.endpoint.kind == next.endpoint.kind else {
            throw DriverError("the file panel receiver changed before the click", code: .staleTarget)
        }
        let url: URL?
        if let control = current.sheetControl {
            url = control.fileURL
        } else {
            // The service can now hit the file directly instead of returning
            // the coarse sheet whose visible content supplied the original URL.
            let reads = query.serviceReads(min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.15))
            if previous.elementProcess == next.elementProcess, CFEqual(previous.element, next.element) {
                url = try reads.value(next.element, kAXURLAttribute) as? URL
            } else {
                let role = try reads.value(next.element, kAXRoleAttribute) as? String
                url = try NativeHostedPointerContent.sheetPointerControl(next.element, role: role, using: reads)?.fileURL
            }
        }
        guard let url else { throw DriverError("the original file at the click point cannot be confirmed", code: .observationIncomplete) }
        guard url == expected else { throw DriverError("the file at the original click point changed", code: .staleTarget) }
        return FileAtPress(element: next.element, url: expected)
    }

    func recheckCapturedPosition(
        host: WindowGeometry.WindowMapping, nativeWindow: AXUIElement?, point: CGPoint, kind: NativePointerIntent.Kind,
        windowHit: () -> NativeInputWindowHit,
        using query: Queries = .init(), allowForegroundDragRecovery: Bool = false, singleLeftClick: Bool = false
    ) throws -> Self {
        try RequestDiagnostics.checkCancellation()
        guard host.pid == presenter, host.id == (remote?.host.id ?? eventWindow.id) else {
            throw DriverError("the captured pointer's original window changed after positioning", code: .staleTarget)
        }
        // Do not reuse a foreground or AX hit sampled before positioning.
        let confirmLocalScrollViewport = if case .positioningOnly = hostEvidence { kind == .scroll } else { false }
        let phase = CapturedPositionPhase.afterPositioning(confirmLocalScrollViewport: confirmLocalScrollViewport)
        var current = try resolvePressPoint {
            try Self.resolve(host, nativeWindow: nativeWindow, element: nil, at: point, using: query,
                capturedPositionPhase: phase, checkBackgroundDragEndpoint: allowForegroundDragRecovery && kind == .drag
                    && remote == nil && !hostEvidence.isConfirmed, singleLeftClick: singleLeftClick,
                capturedWheel: kind == .scroll, hostedScrollRoot: hostedScrollRoot)
        }
        try RequestDiagnostics.checkCancellation()
        if let file = sheetControl?.fileURL {
            try confirmFile(file, at: current, using: query)
            current.sheetControl = sheetControl
            return current
        }
        if case .positioningOnly(let originalHit, let originalPID) = hostEvidence {
            let sameHitIsOutsideOriginal = if case .siblingDocument(let hit, let pid) = current.hostEvidence {
                pid == originalPID && CFEqual(hit, originalHit)
            } else { false }
            // Locating that exact hit in a sibling removes the original uncertainty.
            // It supplies no evidence for switching an already selected receiver.
            if current.remote != nil || current.hostEvidence.isConfirmed || sameHitIsOutsideOriginal { return current }
            // The app-wide query may still describe an unlocated foreign hit.
            // An independent exact local hit at the same point can confirm the
            // original directed route without activating or replaying the move.
            let sample = windowHit()
            let hit = sample.windowID == host.id ? sample.accessibilityElement ?? query.systemHit(point) : nil
            let confirmed = hit.map {
                query.actualPID($0) == host.pid
                    && Self.confirmsCapturedLocalPoint($0, nativeWindow: nativeWindow, host: host, phase: phase, using: query)
            } ?? false
            try RequestDiagnostics.checkCancellation()
            guard confirmed else {
                throw DriverError("the captured point has no confirmed receiver after positioning", code: .inputUnavailable)
            }
            current.hostEvidence = .confirmed
            diagnose([
                "kind": "pointer_recipient_resolution", "presenterPID": host.pid, "hostWindow": host.id,
                "recipientPID": host.pid, "eventWindow": host.id, "source": Source.systemWidePoint.rawValue,
                "resolution": "positionedOriginalLocalPoint",
            ])
            return current
        }
        func changed() -> DriverError {
            DriverError("the captured point receiver changed after positioning", code: .inputUnavailable)
        }
        guard let next = current.remote else {
            if remote != nil, current.hostEvidence.isConfirmed || hostedScrollRoot != nil { throw changed() }
            // Coarse or missing AX does not contradict the original route.
            // The dispatch boundary still checks it against the live window.
            return self
        }
        if let previous = remote {
            // The freshly proved AX leaf can come from a different proxy
            // process. Only the window endpoint is the event destination.
            guard current.eventWindow.id == eventWindow.id, previous.process == next.process,
                previous.endpoint.kind == next.endpoint.kind
            else { throw changed() }
        } else if hostEvidence.isConfirmed {
            throw changed()
        } else if case .localClickHit(let prior) = hostEvidence, query.actualPID(prior) == host.pid,
            Self.confirmsCapturedLocalPoint(prior, nativeWindow: nativeWindow, host: host,
                                            phase: .beforePositioning, using: query)
        {
            throw changed()
        }
        // A finer hit may establish the exact service before the first input;
        // a replaced leaf may still name the same original service endpoint.
        return current
    }

    func validate(
        host: WindowGeometry.WindowMapping, continuingDrag: Bool = false, pressPoint: CGPoint? = nil, using query: Queries,
        onServiceWindow: (Bool) -> Void = { _ in }
    ) throws -> WindowGeometry.WindowMapping {
        guard let remote else {
            guard host.id == eventWindow.id, host.pid == presenter else {
                throw DriverError("the original pointer window changed", code: .staleTarget)
            }
            return host
        }
        func originalEndpoint() throws -> Endpoint? {
            // After this drag's down, tracking belongs to the selected event window.
            // The original AX leaf may be replaced without interrupting that sequence.
            if continuingDrag { return query.process(remote.process.pid) == remote.process ? remote.endpoint : nil }
            guard query.process(remote.elementProcess.pid) == remote.elementProcess,
                query.actualPID(remote.element) == remote.elementProcess.pid,
                query.belongs(remote.element, remote.nativeHost, host),
                query.process(remote.process.pid) == remote.process,
                let endpoint = try query.endpoint(remote.element), endpoint.pid == remote.endpoint.pid,
                endpoint.kind == remote.endpoint.kind, query.windowID(endpoint.element) == eventWindow.id
            else { return nil }
            return endpoint
        }
        guard host.id == remote.host.id, host.pid == remote.host.pid,
            query.process(host.pid) == remote.hostProcess,
            let endpoint = try originalEndpoint()
        else {
            throw DriverError("the remote pointer recipient or its original window changed", code: .staleTarget)
        }
        guard let current = try Self.serviceMapping(
            endpoint, id: eventWindow.id, allowAX: remote.allowsServiceWindowGeometry && !continuingDrag,
            ownerError: .staleTarget, using: query) else {
            throw DriverError("the remote pointer window address changed", code: .staleTarget)
        }
        if let pressPoint, !current.geometry.frame.contains(pressPoint) {
            throw DriverError("the requested point is outside its current content window", code: .inputUnavailable)
        }
        // Same service window may move with the displayed host. Refresh only
        // its event-coordinate transform, never the selected receiver/target.
        onServiceWindow(current.publiclyListed)
        return Self.mapping(current.geometry, imageBasis: host)
    }

    /// A withdrawn AppKit window can still receive the packets while neither
    /// its native view nor its WebView receives a new screenshot click.
    func requireCapturedPressSurface(
        declaredWindow: CGWindowID?,
        readWithdrawal: @MainActor (WindowGeometry.WindowMapping, AXUIElement?, CGWindowID?) throws -> String? = withdrawnClickSurface
    ) throws {
        guard case .noClickHit(let window) = hostEvidence,
              let reason = try readWithdrawal(eventWindow, window, declaredWindow) else { return }
        throw DriverError("\(reason); the captured click has no current content receiver", code: .inputUnavailable)
    }

    func canRelease(using query: Queries = .init(), publiclyListed: Bool? = nil) -> Bool {
        guard let remote else { return true }
        guard query.process(remote.process.pid) == remote.process else { return false }
        return query.catalogue(eventWindow.id).permitsRelease(
            to: eventWindow, previouslyPublic: publiclyListed ?? remote.publicWindowAtResolution)
    }

    static func canReleaseLocal(
        _ window: WindowGeometry.WindowMapping, process: NativeProcessIdentity, capturedPublicWindow: CGWindowID?,
        using query: Queries = .init()
    ) -> Bool {
        guard window.pid == process.pid, query.process(window.pid) == process else { return false }
        // An image retains the exact WindowServer row that supplied this address. An optional
        // editor or AX-only window may never appear in that public catalogue.
        guard capturedPublicWindow == window.id else { return true }
        return query.catalogue(window.id).permitsRelease(to: window, previouslyPublic: true)
    }

    /// A drag can move its receiving window. Cleanup may refresh only this
    /// captured destination's transform, without requiring a still-live control
    /// or host; closing the target is a normal consequence of mouse-down.
    func releaseWindow(
        host: WindowGeometry.WindowMapping?, lastConfirmed: WindowGeometry.WindowMapping,
        using query: Queries = .init()
    ) -> WindowGeometry.WindowMapping {
        guard let remote else {
            guard let host, host.id == eventWindow.id, host.pid == presenter else { return lastConfirmed }
            return host
        }
        guard query.process(remote.process.pid) == remote.process, let current = query.catalogue(eventWindow.id).window?.mapping,
            current.id == eventWindow.id, current.pid == eventWindow.pid
        else { return lastConfirmed }
        return Self.mapping(current, imageBasis: host ?? remote.host)
    }
}
