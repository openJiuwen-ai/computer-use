// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// An optional, read-only qualification for the original window's passive title.
@MainActor enum NativeKeyboardTitleActivation {
    enum PreviousKey {
        case local(CGWindowID)
        case pointerWindow(CGWindowID)
        case noKeyWindow
        case hosted(NativeHostedKeyboardFocus)

        var id: CGWindowID? {
            switch self {
            case .local(let id), .pointerWindow(let id): return id
            case .noKeyWindow: return nil
            case .hosted(let focus): return focus.window.id
            }
        }
    }

    /// A physical click depends on the presenting window, even when a WebView
    /// has no native text editor. A keyboard handoff keeps its own stricter proof.
    static func reportedPointerWindow(
        _ root: AXUIElement, original: AXUIElement, mapping: WindowGeometry.WindowMapping
    ) -> CGWindowID? {
        guard let window = AXAccess.element(root, kAXFocusedWindowAttribute) else { return nil }
        if CFEqual(window, original) { return mapping.id }
        guard BackgroundEvents.accessibilityProcessID(window) == mapping.pid,
              let id = BackgroundEvents.nativeWindowID(window), id != kCGNullWindowID else { return nil }
        return id
    }

    /// A previous key window can hand off to a confirmed native editor for
    /// keyboard input or focus addressed to the exact native editor.
    /// A numeric-range replacement also needs its selected editing mechanism.
    static func previousKeyWindow(
        _ request: NativeKeyboardIntent, windowScoped: Bool, addressedElement: Bool = false,
        replacement: NativeReplacementUnit.Selection? = nil,
        attached: Bool, foreground: Bool, active: Bool?,
        target: CGWindowID, nativeTextTarget: () throws -> Bool, current: () -> CGWindowID?,
        hosted: () throws -> NativeHostedKeyboardFocus?
    ) rethrows -> PreviousKey? {
        let windowIntent = request.kind == .key || request.kind == .insert || request.kind == .paste
        let elementIntent = request.kind == .focus || windowIntent
            || (request.kind == .replace && replacement == .range)
        guard (windowScoped && windowIntent) || (addressedElement && elementIntent),
            !attached, !foreground, active == true
        else { return nil }
        let local = current()
        guard local != target else { return nil }
        if request.kind == .key && windowScoped {
            if let local { return .local(local) }
            if request.usesWindowCommand() { return nil }
        }
        guard try nativeTextTarget() else { return nil }
        if let local { return .local(local) }
        guard let previous = try hosted(), previous.window.id != target else { return nil }
        return .hosted(previous)
    }

    static func coldCommandCandidate(
        active: Bool?, awaitingTitleActivation: Bool, localReceiverConfirmed: Bool,
        reportsOriginalWindowWithoutFocus: Bool
    ) -> Bool {
        (active == false || awaitingTitleActivation)
            && (localReceiverConfirmed || reportsOriginalWindowWithoutFocus)
    }

    @MainActor struct Query {
        var pid: (AXUIElement) -> pid_t? = { element in
            var pid: pid_t = 0
            return AXUIElementGetPid(element, &pid) == .success ? pid : nil
        }
        var string: (AXUIElement, String) -> String? = { AXAccess.read($0, $1).value as? String }
        var element: @MainActor (AXUIElement, String) -> AXUIElement? = AXAccess.element
        var proxy: (AXUIElement) -> AXRead<CFTypeRef> = { AXAccess.read($0, kAXProxyAttribute) }
        var hint: @MainActor (AXUIElement) -> WindowSelection.Hint? = WindowGeometry.hint
        var frame: @MainActor (AXUIElement) -> CGRect? = AXAccess.frame
        var actions: (AXUIElement) -> [String]? = { element in
            var raw: CFArray?
            guard AXUIElementCopyActionNames(element, &raw) == .success else { return nil }
            return raw as? [String]
        }
        var hit: (CGPoint, pid_t) -> AXUIElement? = {
            NativeInputWindowQuery.pointHit(at: $0, application: $1).element
        }
        var nativeWindowID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
        var activationPoint: @MainActor (AXUIElement) -> CGPoint? = AXAccess.activationPoint
        var currentWindow: @MainActor (CGWindowID) -> NativeInputWindowHit.PublicWindow? = {
            guard let row = WindowServerInfo.window($0) else { return nil }
            return NativeInputWindowQuery.row(row)
        }
        var children: (AXUIElement) -> [AXUIElement]? = { AXAccess.elements($0, kAXChildrenAttribute, limit: 64) }
        var scrollContents: (AXUIElement) -> [AXUIElement]? = { AXAccess.elements($0, kAXContentsAttribute, limit: 1) }
        var actualPID: @MainActor (AXUIElement) -> pid_t? = BackgroundEvents.accessibilityProcessID
        var nativeTextSelection: @MainActor (AXUIElement) -> Bool = { element in
            guard let entry = NativeKeyboardTextEntry.read(element), entry.isPlainTextControl else { return false }
            return entry.selection(element) != nil
        }
    }

    private static let windowControls = [
        (kAXCloseButtonAttribute, kAXCloseButtonSubrole), (kAXMinimizeButtonAttribute, kAXMinimizeButtonSubrole),
        (kAXZoomButtonAttribute, kAXZoomButtonSubrole), (kAXFullScreenButtonAttribute, kAXFullScreenButtonSubrole),
    ]

    /// A document may expose no window-local focus. A single native editor can
    /// still be identified directly or through its declared scrolling content.
    static func hasNativeTextTarget(
        _ window: AXUIElement, pid: pid_t, matching expected: AXUIElement? = nil, query: Query = Query()
    ) throws -> Bool {
        try RequestDiagnostics.checkCancellation()
        let reported = expected ?? query.element(window, kAXFocusedUIElementAttribute)
        if let reported, !CFEqual(reported, window) {
            // An addressed editor or a receiver reported by this window already
            // has an identity. Sibling decorations do not qualify its selection.
            guard query.actualPID(reported) == pid,
                query.element(reported, kAXWindowAttribute).map({ CFEqual($0, window) }) == true
            else { return false }
            let available = query.nativeTextSelection(reported)
            try RequestDiagnostics.checkCancellation()
            return available
        }
        guard let editor = try documentEditor(window, pid: pid, query: query) else { return false }
        let hasSelection = query.nativeTextSelection(editor)
        try RequestDiagnostics.checkCancellation()
        return hasSelection
    }

    private static func contentRoot(
        _ window: AXUIElement, pid: pid_t, matching expected: AXUIElement?, query: Query
    ) throws -> AXUIElement? {
        if let expected {
            // The original editor has an identity. Follow its direct owners
            // without enumerating unrelated controls in a possibly large window.
            guard let parent = query.element(expected, kAXParentAttribute) else { return nil }
            if CFEqual(parent, window) { return expected }
            guard var owner = query.element(parent, kAXParentAttribute) else {
                return query.children(window)?.contains(where: { CFEqual($0, parent) }) == true ? parent : nil
            }
            if CFEqual(owner, window) { return parent }

            // A split view lays out native scroll editors without changing
            // which document owns the addressed leaf. This never discovers
            // an editor for a window command by choosing a pane.
            guard query.string(parent, kAXRoleAttribute) == kAXScrollAreaRole else { return nil }
            var visited = Set<AXUIElement>()
            while visited.count < 16 {
                try RequestDiagnostics.checkCancellation()
                guard visited.insert(owner).inserted, query.string(owner, kAXRoleAttribute) == kAXSplitGroupRole,
                    query.actualPID(owner) == pid,
                    query.element(owner, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
                    let next = query.element(owner, kAXParentAttribute)
                else { return nil }
                if CFEqual(next, window) { return parent }
                owner = next
            }
            return nil
        }
        guard let children = query.children(window) else { return nil }
        let chrome = ([kAXTitleUIElementAttribute, kAXProxyAttribute] + windowControls.map { $0.0 })
            .compactMap { query.element(window, $0) }
        let content = children.filter { child in !chrome.contains { CFEqual(child, $0) } }
        if content.count == 1 { return content.first }

        // Status menus can expose a title either by relation or as a
        // separate passive label on the title row. Neither its wording nor
        // the number/order of controls identifies the document.
        guard query.string(window, kAXDocumentAttribute)?.isEmpty == false else { return nil }
        let menus = content.filter { query.string($0, kAXRoleAttribute) == kAXMenuButtonRole }
        let labels = menus.compactMap { query.element($0, kAXTitleUIElementAttribute) }
            .filter { query.string($0, kAXRoleAttribute) == kAXStaticTextRole }
        let decorations = menus + labels
        let body = content.filter { candidate in !decorations.contains { CFEqual($0, candidate) } }
        guard let root = body.first(where: { query.string($0, kAXRoleAttribute) == kAXScrollAreaRole })
        else { return nil }
        if body.count == 1 { return root }
        guard let title = query.element(window, kAXTitleUIElementAttribute),
            let titleFrame = query.frame(title), !titleFrame.isEmpty,
            let textFrame = query.frame(root), !textFrame.isEmpty, titleFrame.maxY <= textFrame.minY
        else { return nil }
        for extra in body where !CFEqual(extra, root) {
            guard query.string(extra, kAXRoleAttribute) == kAXStaticTextRole,
                query.element(extra, kAXParentAttribute).map({ CFEqual($0, window) }) == true,
                let label = query.frame(extra), !label.isEmpty, label.maxY <= textFrame.minY,
                label.midY >= titleFrame.minY, label.midY < titleFrame.maxY
            else { return nil }
        }
        return root
    }

    /// A keyboard preparation and a direct document edit establish their own
    /// text and receiver requirements after resolving the original editor.
    static func documentEditor(
        _ window: AXUIElement, pid: pid_t, matching expected: AXUIElement? = nil, query: Query = Query()
    ) throws -> AXUIElement? {
        try RequestDiagnostics.checkCancellation()
        guard let contentRoot = try contentRoot(window, pid: pid, matching: expected, query: query) else { return nil }
        let editor: AXUIElement
        if query.string(contentRoot, kAXRoleAttribute) == kAXScrollAreaRole {
            // Standard AppKit scroll views include their scrollers in Children
            // and expose the actual editor separately as their sole Contents.
            guard query.actualPID(contentRoot) == pid,
                query.element(contentRoot, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
                let contents = query.scrollContents(contentRoot), contents.count == 1, let candidate = contents.first,
                let children = query.children(contentRoot), children.filter({ CFEqual($0, candidate) }).count == 1,
                query.element(candidate, kAXParentAttribute).map({ CFEqual($0, contentRoot) }) == true
            else { return nil }
            let bars = [kAXVerticalScrollBarAttribute, kAXHorizontalScrollBarAttribute].compactMap {
                query.element(contentRoot, $0)
            }
            guard children.allSatisfy({ child in
                CFEqual(child, candidate) || (bars.contains { CFEqual(child, $0) }
                    && query.string(child, kAXRoleAttribute) == kAXScrollBarRole)
            }) else { return nil }
            editor = candidate
        } else {
            editor = contentRoot
        }
        guard expected.map({ CFEqual(editor, $0) }) ?? true, query.actualPID(editor) == pid,
            query.element(editor, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
            query.children(editor)?.isEmpty == true
        else { return nil }
        try RequestDiagnostics.checkCancellation()
        return editor
    }

    /// A dismissed dialog can leave a locally active application without
    /// any key window. An AX timeout or a different document is insufficient
    /// evidence for an additional title press.
    static func keylessPoint(
        element: AXUIElement, window: WindowGeometry.WindowMapping, contentPoint: CGPoint
    ) throws -> CGPoint? {
        let root = AXUIElementCreateApplication(window.pid)
        guard AXUIElementSetMessagingTimeout(root, 0.035) == .success,
            AXAccess.read(root, kAXFrontmostAttribute).value as? Bool == true,
            case .unavailable(.noValue) = AXAccess.read(root, kAXFocusedWindowAttribute),
            let main = AXAccess.element(root, kAXMainWindowAttribute), CFEqual(main, element),
            let receiver = AXAccess.element(root, kAXFocusedUIElementAttribute),
            BackgroundEvents.nativeWindowID(receiver) == window.id else { return nil }
        let query = Query()
        if query.element(element, kAXTitleUIElementAttribute) != nil {
            return try point(element: element, window: window, contentPoint: contentPoint, query: query)
        }
        return try windowFramePoint(element: element, window: window, contentPoint: contentPoint, query: query)
    }

    /// With a custom title bar, only the bare window frame above the
    /// standard buttons can qualify. Never click the web or group content
    /// behind it, a caption control or a sibling sharing the same location.
    static func windowFramePoint(
        element: AXUIElement, window: WindowGeometry.WindowMapping, contentPoint: CGPoint, query: Query
    ) throws -> CGPoint? {
        let frame = window.frame
        guard window.id != 0, query.pid(element) == window.pid, query.nativeWindowID(element) == window.id,
            query.string(element, kAXRoleAttribute) == kAXWindowRole,
            query.string(element, kAXSubroleAttribute) == kAXStandardWindowSubrole,
            frame.contains(contentPoint), let content = query.hit(contentPoint, window.pid),
            !CFEqual(content, element), query.nativeWindowID(content) == window.id else { return nil }
        func button(_ key: String, _ role: String) -> CGRect? {
            guard let control = query.element(element, key), query.pid(control) == window.pid,
                query.string(control, kAXRoleAttribute) == kAXButtonRole, query.string(control, kAXSubroleAttribute) == role,
                let bounds = query.frame(control), !bounds.isEmpty, frame.contains(bounds) else { return nil }
            return bounds
        }
        guard let close = button(kAXCloseButtonAttribute, kAXCloseButtonSubrole),
            let minimize = button(kAXMinimizeButtonAttribute, kAXMinimizeButtonSubrole),
            close.minY == minimize.minY, close.maxY == minimize.maxY, !close.intersects(minimize),
            close.maxY < frame.midY, contentPoint.y > close.maxY, close.minY > frame.minY
        else { return nil }
        let point = CGPoint(x: frame.midX, y: (frame.minY + close.minY) / 2)
        for x in [point.x - close.width / 2, point.x + close.width / 2, point.x] {
            try RequestDiagnostics.checkCancellation()
            guard let hit = query.hit(CGPoint(x: x, y: point.y), window.pid), CFEqual(hit, element) else { return nil }
        }
        return point
    }

    static func point(
        element: AXUIElement, window: WindowGeometry.WindowMapping, coveringWindow: CGWindowID? = nil,
        contentPoint: CGPoint? = nil
    ) throws -> CGPoint? {
        try point(element: element, window: window, coveringWindow: coveringWindow, contentPoint: contentPoint, query: Query())
    }

    static func point(
        element: AXUIElement, window: WindowGeometry.WindowMapping, coveringWindow: CGWindowID? = nil,
        contentPoint: CGPoint? = nil, query: Query
    ) throws -> CGPoint? {
        try RequestDiagnostics.checkCancellation()
        guard window.id != kCGNullWindowID, query.pid(element) == window.pid,
            query.string(element, kAXRoleAttribute) == kAXWindowRole,
            query.string(element, kAXSubroleAttribute) == kAXStandardWindowSubrole,
            let hint = query.hint(element), hint.id == window.id, let frame = hint.frame,
            WindowSelection.sameFrame(frame, window.frame),
            let title = query.element(element, kAXTitleUIElementAttribute), query.pid(title) == window.pid,
            query.string(title, kAXRoleAttribute) == kAXStaticTextRole, query.actions(title)?.isEmpty == true,
            let titleFrame = query.hint(title)?.frame, !titleFrame.isEmpty, frame.contains(titleFrame)
        else { return nil }
        let owners = [query.element(title, kAXParentAttribute), query.element(title, kAXWindowAttribute)].compactMap { $0 }
        guard !owners.isEmpty, owners.allSatisfy({ CFEqual($0, element) }) else { return nil }
        let point = CGPoint(x: titleFrame.midX, y: titleFrame.midY)
        guard point.y < frame.midY else { return nil }
        switch query.proxy(element) {
        case .value(let raw):
            guard CFGetTypeID(raw) == AXUIElementGetTypeID() else { return nil }
            let proxy = unsafeDowncast(raw, to: AXUIElement.self)
            guard !CFEqual(title, proxy), let proxyFrame = query.hint(proxy)?.frame,
                !proxyFrame.isEmpty, !proxyFrame.contains(point) else { return nil }
        case .unsupported, .unavailable(.noValue): break
        case .invalid, .unavailable: return nil
        }

        // The standard window buttons locate the title row. They are never input targets.
        var hasDeclaredButton = false
        let inTitleRow = try windowControls.contains { key, subrole in
            try RequestDiagnostics.checkCancellation()
            guard let button = query.element(element, key) else { return false }
            hasDeclaredButton = true
            guard query.pid(button) == window.pid,
                query.string(button, kAXRoleAttribute) == kAXButtonRole, query.string(button, kAXSubroleAttribute) == subrole,
                let bounds = query.hint(button)?.frame, !bounds.isEmpty, frame.contains(bounds)
            else { return false }
            return point.y >= bounds.minY && point.y < bounds.maxY && !bounds.contains(point)
        }
        if !inTitleRow {
            // Some standard windows have no title buttons. For a known content click,
            // the window's activation point can independently locate its title row.
            // The complete child list must separate that row from the business point.
            guard !hasDeclaredButton, let contentPoint, let activation = query.activationPoint(element), frame.contains(activation),
                  activation.y >= titleFrame.minY, activation.y < titleFrame.maxY,
                  let children = query.children(element), children.filter({ CFEqual($0, title) }).count == 1 else { return nil }
            var containsContentPoint = false
            for child in children where !CFEqual(child, title) {
                try RequestDiagnostics.checkCancellation()
                guard query.pid(child) == window.pid, let bounds = query.hint(child)?.frame,
                    !bounds.isNull, !bounds.isInfinite, !bounds.contains(point) else { return nil }
                if bounds.contains(contentPoint) { containsContentPoint = true }
            }
            guard containsContentPoint, !titleFrame.contains(contentPoint) else { return nil }
            try RequestDiagnostics.checkCancellation()
            guard let hit = query.hit(point, window.pid), CFEqual(hit, title) else { return nil }
            try RequestDiagnostics.checkCancellation()
            return point
        }
        try RequestDiagnostics.checkCancellation()
        let hit = query.hit(point, window.pid)
        try RequestDiagnostics.checkCancellation()
        guard let hit else { return nil }
        if CFEqual(hit, title) { return point }

        // An application hit can legitimately see the old key window over the
        // addressed one. Only that exact sibling can explain the displaced hit.
        guard let coveringWindow, coveringWindow != kCGNullWindowID, coveringWindow != window.id,
            query.pid(hit) == window.pid else { return nil }
        var hitWindow = query.nativeWindowID(hit)
        if hitWindow == nil, let owner = query.element(hit, kAXWindowAttribute), query.pid(owner) == window.pid,
            query.string(owner, kAXRoleAttribute) == kAXWindowRole {
            hitWindow = query.nativeWindowID(owner)
        }
        guard hitWindow == coveringWindow, let row = query.currentWindow(coveringWindow),
            row.id == coveringWindow, row.pid == window.pid, row.frame.contains(point),
            let children = query.children(element) else { return nil }

        // The directed click addresses this window, so test its own chrome.
        // A container over the point or an unreadable child leaves it ambiguous.
        var foundTitle = false
        for child in children {
            try RequestDiagnostics.checkCancellation()
            if CFEqual(child, title) {
                guard !foundTitle else { return nil }
                foundTitle = true
            } else {
                guard let bounds = query.hint(child)?.frame, !bounds.isEmpty,
                    [bounds.origin.x, bounds.origin.y, bounds.size.width, bounds.size.height].allSatisfy(\.isFinite),
                    !bounds.contains(point) else { return nil }
            }
        }
        return foundTitle ? point : nil
    }
}
