// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation
@preconcurrency import ScreenCaptureKit

struct PickerWindowSelection {
    struct Window {
        let id: CGWindowID
        let ownerPID: pid_t?
    }

    let isWindow: Bool
    let windows: [Window]
    let displays: [CGDirectDisplayID]
    let applications: [pid_t]

    @available(macOS 15.2, *)
    init(filter: SCContentFilter) {
        self.init(
            isWindow: filter.style == .window,
            windows: filter.includedWindows.map { Window(id: $0.windowID, ownerPID: $0.owningApplication?.processID) },
            displays: filter.includedDisplays.map(\.displayID),
            applications: filter.includedApplications.map(\.processID))
    }

    init(isWindow: Bool, windows: [Window], displays: [CGDirectDisplayID], applications: [pid_t]) {
        self.isWindow = isWindow
        self.windows = windows
        self.displays = displays
        self.applications = applications
    }

    func validate(window: CGWindowID, ownerPID: pid_t) throws {
        guard isWindow, windows.count == 1, let selected = windows.first, displays.isEmpty else {
            throw PickerWindowAuthorizationFailure.selectionIsNotOneWindow
        }
        guard selected.id == window else { throw PickerWindowAuthorizationFailure.differentWindow }
        // Matching application metadata can accompany the one selected window.
        guard selected.ownerPID == ownerPID, applications.allSatisfy({ $0 == ownerPID }) else {
            throw PickerWindowAuthorizationFailure.differentOwner
        }
    }
}

enum PickerWindowAuthorizationFailure: ClassifiedFailure, CustomStringConvertible {
    case inspectionUnavailable
    case selectionIsNotOneWindow
    case differentWindow
    case differentOwner
    case windowUnconfirmed
    case authorizationEnded

    var code: FailureCode { .observationIncomplete }

    var description: String {
        switch self {
        case .inspectionUnavailable: "exact window sharing selection requires macOS 15.2 or later"
        case .selectionIsNotOneWindow: "the sharing selection does not identify exactly one window"
        case .differentWindow: "the sharing selection does not match the original window"
        case .differentOwner: "the sharing selection does not match the original window owner"
        case .windowUnconfirmed: "the original shared window cannot be confirmed"
        case .authorizationEnded: "the original window sharing authorization has ended"
        }
    }
}

/// One live driver owns its picker selections. Each grant retains the exact
/// filter returned to that driver and belongs to this store alone.
@MainActor final class PickerWindowAuthorizationStore<Filter: AnyObject> {
    final class Grant {
        let window: CGWindowID
        let owner: NativeProcessIdentity
        let filter: Filter

        fileprivate init(window: CGWindowID, owner: NativeProcessIdentity, filter: Filter) {
            self.window = window
            self.owner = owner
            self.filter = filter
        }
    }

    enum OwnerObservation {
        case window(pid_t, NativeProcessIdentity?)
        case absent
        case unavailable
    }

    private let selection: (Filter) throws -> PickerWindowSelection
    private let observeOwner: (CGWindowID) -> OwnerObservation
    private var grants = [CGWindowID: Grant]()

    init(
        selection: @escaping (Filter) throws -> PickerWindowSelection,
        observeOwner: @escaping (CGWindowID) -> OwnerObservation
    ) {
        self.selection = selection
        self.observeOwner = observeOwner
    }

    @discardableResult func authorize(
        _ filter: Filter, window: CGWindowID, owner: NativeProcessIdentity
    ) throws -> Grant {
        let grant = Grant(window: window, owner: owner, filter: filter)
        try selection(filter).validate(window: window, ownerPID: owner.pid)
        try validateOwner(grant)
        grants[window] = grant
        return grant
    }

    func requireCurrent(_ grant: Grant) throws {
        guard isCurrent(grant) else { throw PickerWindowAuthorizationFailure.authorizationEnded }
        do { try selection(grant.filter).validate(window: grant.window, ownerPID: grant.owner.pid) }
        catch {
            revoke(grant)
            throw error
        }
        try validateOwner(grant)
    }

    func isCurrent(_ grant: Grant) -> Bool { grants[grant.window] === grant }

    func revoke(_ grant: Grant) {
        guard isCurrent(grant) else { return }
        grants.removeValue(forKey: grant.window)
    }

    func revokeAll() { grants.removeAll() }

    private func validateOwner(_ grant: Grant) throws {
        switch observeOwner(grant.window) {
        case .window(let pid, let identity):
            if pid != grant.owner.pid || identity.map({ $0 != grant.owner }) == true {
                revoke(grant)
                throw PickerWindowAuthorizationFailure.differentOwner
            }
            guard identity != nil else { throw PickerWindowAuthorizationFailure.windowUnconfirmed }
        case .absent:
            grants.removeValue(forKey: grant.window)
            throw PickerWindowAuthorizationFailure.windowUnconfirmed
        case .unavailable:
            throw PickerWindowAuthorizationFailure.windowUnconfirmed
        }
    }
}

typealias PickerWindowAuthorizations = PickerWindowAuthorizationStore<SCContentFilter>

extension PickerWindowAuthorizationStore where Filter == SCContentFilter {
    convenience init() {
        self.init(selection: { filter in
            guard #available(macOS 15.2, *) else { throw PickerWindowAuthorizationFailure.inspectionUnavailable }
            return PickerWindowSelection(filter: filter)
        }, observeOwner: { id in
            switch WindowServerInfo.read(id) {
            case .present(let row):
                guard let pid = (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value, pid > 0
                else { return .unavailable }
                return .window(pid, NativeProcessIdentity.read(pid))
            case .absent: return .absent
            case .unavailable: return .unavailable
            }
        })
    }
}
