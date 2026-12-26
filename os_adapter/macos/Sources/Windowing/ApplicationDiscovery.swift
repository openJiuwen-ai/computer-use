// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Installation discovery and running-instance selection share one registry.
/// AX trees, window capture and foreground selection play no part in identity.
@MainActor final class ApplicationDiscovery {
    private let instances = ApplicationInstances<NSRunningApplication>()
    private let reportedBundleURL: (NSRunningApplication) -> URL?
    private var confirmedLaunches = [NSRunningApplication: NativeInstallation]()

    init(reportedBundleURL: @escaping (NSRunningApplication) -> URL? = { $0.bundleURL }) {
        self.reportedBundleURL = reportedBundleURL
    }
    var endedApplicationIDs: [String] { instances.ended }
    private var applicationRoots: [URL] {
        ["/Applications", "/System/Applications", "/System/Library/CoreServices", NSHomeDirectory() + "/Applications"]
            .map { URL(fileURLWithPath: $0) }
    }

    private func running(at path: URL? = nil) -> [NSRunningApplication] {
        let exact = path?.standardizedFileURL.resolvingSymlinksInPath().path
        let live = Set(NSWorkspace.shared.runningApplications).union(confirmedLaunches.keys).filter { app in
            // Exact lookups need every process at this installation, but no
            // metadata or lifetime checks on unrelated applications.
            if let exact, bundleURL(for: app)?.standardizedFileURL.resolvingSymlinksInPath().path != exact {
                return false
            }
            return !app.isTerminated && app.processIdentifier > 0 && !NativeProcessIdentity.isGone(app.processIdentifier)
                && app.processIdentifier != ProcessInfo.processInfo.processIdentifier && !NativeDesktopDecoration.isRenderer(app)
        }
        if exact == nil {
            instances.retire { $0.isTerminated || NativeProcessIdentity.isGone($0.processIdentifier) }
            confirmedLaunches = confirmedLaunches.filter { live.contains($0.key) }
        }
        return Array(live)
    }

    /// LaunchServices can register a live instance before publishing its bundle.
    /// The catalogue and last pre-dispatch lookup must agree during that gap.
    private func bundleURL(for app: NSRunningApplication) -> URL? {
        if let reported = reportedBundleURL(app) {
            confirmedLaunches.removeValue(forKey: app)
            return reported
        }
        guard let installation = confirmedLaunches[app], (try? installation.validate()) != nil else { return nil }
        return installation.url
    }

    func confirmsLaunch(of installation: NativeInstallation, for app: NSRunningApplication) throws -> Bool {
        let bundle = bundleURL(for: app)
        guard try installation.confirmsLaunch(bundle: bundle, executable: app.executableURL) else { return false }
        if bundle == nil { confirmedLaunches[app] = installation }
        return true
    }

    func runningInstances(of installation: NativeInstallation) -> [NSRunningApplication] {
        running(at: installation.url)
    }

    func selector(for app: NSRunningApplication) -> String? {
        guard !app.isTerminated, app.processIdentifier > 0, !NativeProcessIdentity.isGone(app.processIdentifier),
              !NativeDesktopDecoration.isRenderer(app) else {
            return nil
        }
        return instances.id(for: app)
    }

    func nativeApplications(
        path: URL? = nil, windowSummary: Bool = false, runningHint: String? = nil,
        runningOnly: Bool = false, continuing: () -> Bool
    ) -> [[String: Any]] {
        let runningApps = running(at: path)
        var summaries: [NSRunningApplication: [NativeWindows.Window]]?
        if windowSummary, let raw = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements],
                                                                kCGNullWindowID) as? [[String: Any]] {
            let windows = NativeWindows.catalogue(raw.filter { !NativeDesktopDecoration.isDecoration($0) })
            summaries = Dictionary(grouping: windows, by: \.application)
        }
        var byID = [String: [String: Any]]()
        let active = runningApps.compactMap { app -> ApplicationCatalog.Running? in
            guard let id = selector(for: app) else { return nil }
            if let summaries {
                let owned = summaries[app] ?? []
                byID[id] = ["count": owned.count, "titles": Array(owned.lazy.compactMap { $0.mapping.title }
                    .filter { !$0.isEmpty }.prefix(2).map { String($0.prefix(512)) })]
            }
            return ApplicationCatalog.Running(
                id: id, url: bundleURL(for: app), identifier: app.bundleIdentifier, name: app.localizedName,
                regularUI: app.activationPolicy == .regular)
        }
        let entries = ApplicationCatalog.list(
            roots: runningOnly ? [] : applicationRoots, running: active, path: path, runningHint: runningHint,
            continuing: continuing
        )
        // An unbundled driver can report English bundle names on a localized
        // desktop. Resolve just the requested alias, never extend the catalogue
        // with unobserved installations returned by the index.
        var localized = Set<String>()
        if let hint = runningHint, path == nil, !runningOnly,
            !entries.contains(where: { $0.id == hint || $0.identifier == hint }), continuing() {
            localized = SpotlightIndex.applicationPaths(named: hint)
        }
        return entries.map { entry in
            var row = entry.nativeJSON
            if let hint = runningHint, let path = entry.path, localized.contains(path),
                entry.displayName != hint, !entry.aliases.contains(hint) {
                row["aliases"] = entry.aliases + [hint]
            }
            row["windowSummary"] = byID[entry.id]
            return row
        }
    }

    func nativeEntry(for app: NSRunningApplication) -> [String: Any]? {
        guard let id = selector(for: app) else { return nil }
        let url = bundleURL(for: app)
        let name =
            [app.localizedName, app.bundleIdentifier, url?.deletingPathExtension().lastPathComponent]
            .compactMap { $0 }.first { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
            ?? "Unnamed application"
        return ApplicationCatalog.Entry(
            id: id, displayName: name, isRunning: true,
            path: url?.standardizedFileURL.resolvingSymlinksInPath().path, identifier: app.bundleIdentifier
        ).nativeJSON
    }

    private func sameName(_ a: String?, _ b: String) -> Bool { a?.localizedCaseInsensitiveCompare(b) == .orderedSame }

    private func matches(_ app: NSRunningApplication, _ selector: String) -> Bool {
        if selector.hasPrefix("/") {
            return bundleURL(for: app)?.standardizedFileURL.resolvingSymlinksInPath().path
                == URL(fileURLWithPath: selector).standardizedFileURL.resolvingSymlinksInPath().path
        }
        return app.bundleIdentifier == selector || sameName(app.localizedName, selector)
            || sameName(bundleURL(for: app)?.deletingPathExtension().lastPathComponent, selector)
    }

    private func installed(_ selector: String) throws -> URL {
        if selector.hasPrefix("/") {
            let url = URL(fileURLWithPath: selector).standardizedFileURL.resolvingSymlinksInPath()
            guard url.pathExtension.lowercased() == "app", Bundle(url: url)?.executableURL != nil else {
                throw DriverError(
                    "application path does not identify an installed .app: \(selector)", code: .invalidRequest)
            }
            return url
        }
        var candidates = Set<URL>()
        for app in NSWorkspace.shared.runningApplications where !NativeDesktopDecoration.isRenderer(app) && matches(app, selector) {
            if let url = bundleURL(for: app) { candidates.insert(url.standardizedFileURL.resolvingSymlinksInPath()) }
        }
        if let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: selector) {
            candidates.insert(url.standardizedFileURL.resolvingSymlinksInPath())
        }
        for url in ApplicationCatalog.installedURLs(roots: applicationRoots) {
            guard let bundle = Bundle(url: url) else { continue }
            if bundle.bundleIdentifier == selector || sameName(url.deletingPathExtension().lastPathComponent, selector)
                || sameName(bundle.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String, selector)
                || sameName(bundle.object(forInfoDictionaryKey: "CFBundleName") as? String, selector)
            {
                candidates.insert(url.standardizedFileURL.resolvingSymlinksInPath())
            }
        }
        guard candidates.count == 1, let url = candidates.first else {
            throw DriverError(
                candidates.isEmpty
                    ? "application not found: \(selector)"
                    : """
                    application selector is ambiguous: \(selector); candidates: \
                    \(candidates.map(\.path).sorted().joined(separator: "; ")); use an absolute .app path
                    """, code: candidates.isEmpty ? .invalidRequest : .ambiguousTarget)
        }
        return url
    }

    private func choose(_ candidates: [NSRunningApplication], selector: String) throws -> NSRunningApplication? {
        guard candidates.count <= 1 else {
            let entries = candidates.compactMap { app -> [String: String]? in
                guard let id = self.selector(for: app) else { return nil }
                return ["id": id, "displayName": app.localizedName ?? app.bundleIdentifier ?? "Unnamed application"]
            }.sorted { $0["id"]! < $1["id"]! }
            let json = String(
                data: try JSONSerialization.data(withJSONObject: entries, options: [.sortedKeys]), encoding: .utf8)!
            throw DriverError(
                "multiple running instances match \(selector); candidates: \(json)", code: .ambiguousTarget,
                next: "use computer.list_windows(app_name=...) with the exact display name, then read the intended app_id and window_ref")
        }
        return candidates.first
    }

    enum Selection {
        case running(NSRunningApplication)
        case installed(URL)
    }

    /// Resolve identity without launching, focusing or reading any UI.
    func locate(_ selector: String) throws -> Selection {
        if ApplicationInstances<NSRunningApplication>.isInstanceSelector(selector) {
            guard let instance = instances.instance(selector) else {
                throw DriverError(
                    "application instance selector expired or belongs to another session", code: .staleTarget,
                    next: "use computer.list_apps() to choose a current instance")
            }
            // Never fall through to installed lookup or launch for an instance ID.
            try BackgroundTarget(instance).validate()
            return .running(instance)
        }
        let active = running()
        if let existing = try choose(active.filter { matches($0, selector) }, selector: selector) {
            return .running(existing)
        }
        let url = try installed(selector)
        if let existing = try choose(
            active.filter { bundleURL(for: $0)?.standardizedFileURL.resolvingSymlinksInPath().path == url.path },
            selector: selector)
        {
            return .running(existing)
        }
        return .installed(url)
    }

    // Spend the original 4.9 s polling allowance more finely while a newly
    // opened app is registering. Slow and windowless processes keep the tail.
    private static let earlyLaunchPolls = [5, 10, 15, 15, 15, 15, 25, 40, 60]

    /// Give a newly registered process time to publish its UI for the enclosing
    /// read. A launch receipt only confirms the original process; a windowless
    /// app need not post NSApplicationDidFinishLaunching to earn that receipt.
    static func waitForLaunchObservation(
        _ target: BackgroundTarget, presentationReady: () -> Bool, installationReady: () throws -> Bool = { true },
        applicationForPID: (pid_t) -> NSRunningApplication? = { NSRunningApplication(processIdentifier: $0) },
        attempts: Int = 57, pause: (() async throws -> Void)? = nil
    ) async throws {
        for attempt in 0..<attempts {
            try RequestDiagnostics.checkCancellation()
            let registered = try target.launchRegistrationReady(applicationForPID: applicationForPID)
            if registered {
                let identified = try installationReady()
                if identified && (attempt + 1 == attempts || presentationReady()) { return }
                if !identified && attempt + 1 == attempts {
                    throw DriverError("the launched process has not published its installation identity",
                                      code: .observationIncomplete)
                }
            }
            if attempt + 1 < attempts {
                if let pause { try await pause() }
                else {
                    let delay = attempt < earlyLaunchPolls.count ? earlyLaunchPolls[attempt] : 100
                    try await Task.sleep(for: .milliseconds(delay))
                }
            }
        }
        throw DriverError(
            "the launched application instance has not registered; no UI input sent", code: .executionFailed,
            next: "allow the selected application to register, then read the same application again")
    }
}
