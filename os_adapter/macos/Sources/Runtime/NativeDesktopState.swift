// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Native resources for one protocol 6 session. There is no second observation
/// cache or remembered keyboard recipient; operations own their input evidence.
@MainActor final class NativeDesktopState {
    private(set) var globalInputAllowed = false
    private(set) var effectPossible = false
    let discovery = ApplicationDiscovery()
    let appSelections: AppSelections
    let applications: NativeApplicationAccess
    let sharing: WindowSharing
    let appObserver = NativeAppObserver()
    let pointer: NativePointerActivity
    private(set) lazy var desktop = DesktopCapture(applications: discovery)
    let accessibilityActivation = AccessibilityActivation()

    init(
        applications: NativeApplicationAccess = NativeApplicationAccess(), appSelections: AppSelections = AppSelections(),
        sharing: WindowSharing = WindowSharing(), pointer: NativePointerActivity = NativePointerActivity()
    ) {
        self.pointer = pointer
        self.applications = applications
        appObserver.resolveSource = { [weak applications] element, owner in
            applications?.eventNode(element, owner: owner)
        }
        self.appSelections = appSelections
        self.sharing = sharing
    }

    func beginRequest() { effectPossible = false }
    func recordEffect() {
        effectPossible = true
        sharing.inputMayChangeWindows(sharing.startedWindowIDs)
    }

    /// Called once by the connection handshake before requests are admitted.
    func configureInputAuthorization(globalInputAllowed: Bool) {
        self.globalInputAllowed = globalInputAllowed
    }
}

extension NativePointerActivity.Window {
    init(_ window: WindowGeometry.WindowMapping) {
        self.init(id: window.id, pid: window.pid, frame: window.frame)
    }
}

extension NativePointerActivity.Operation {
    func posted(
        _ type: CGEventType, at point: CGPoint, window: WindowGeometry.WindowMapping?,
        kind: NativePointerIntent.Kind, count: Int
    ) {
        guard NativeInputActivity.stage != .preparation else { return }
        posted(type, at: point, window: window.map(NativePointerActivity.Window.init), kind: kind.rawValue, count: count)
    }
}
