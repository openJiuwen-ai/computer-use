// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Materialize every representation before an explicit paste. Borrow the
/// clipboard only for a different payload and preserve detected later copies.
@MainActor final class PasteboardTransaction {
    enum RestoreResult { case notUsed, unchanged, restored, ownershipLost, failed }
    enum Handoff: String {
        case unposted, modifierOnly, chordStarted, scopedChordCompleted

        // The main down is reported separately, before a possible cancellation
        // during release. Modifier downs alone cannot invoke the paste.
        var mainKeyPosted: Bool { self == .chordStarted || self == .scopedChordCompleted }
    }

    /// A new owner cannot be treated as a refreshed snapshot of our payload.
    struct OwnershipChanged: ClassifiedFailure, CustomStringConvertible {
        let description: String
        var code: FailureCode { .inputUnavailable }
    }

    // AppKit uses the order of conforming types when choosing a representation.
    private struct Representation: Equatable {
        let type: NSPasteboard.PasteboardType
        let data: Data
    }
    private typealias Contents = [[Representation]]
    private let pasteboard: NSPasteboard
    private let readItems: () -> [NSPasteboardItem]?
    private let original: Contents
    private let initialChange: Int
    private var ownedChange: Int?
    private var changedAt: TimeInterval?
    private var ownedContents: Contents?
    private var completed: RestoreResult?
    private(set) var editObserved = false
    var waitForEditHint: (@MainActor (Int) async -> Bool)?

    private func mutate<T>(
        _ mechanism: String, stage: NativeInputActivity.Stage, matching contents: Contents, generation: Int,
        checking check: (() throws -> Void)? = nil, _ body: () -> T
    ) throws -> T? {
        let effect = NativeInputActivity.begin(
            device: .clipboard, transport: .clipboard, mechanism: mechanism, stage: stage)
        // Activity capture can call into the OS. An intervening user copy
        // must win before both the clear and the subsequent append.
        var invoked = false
        defer { effect?.returned(nativeInvoked: invoked) }
        guard try matches(contents, generation: generation) else { return nil }
        // Reading promised data can outlive a request. Cancellation stops
        // publication, while cleanup must still restore a cleared board.
        try check?()
        invoked = true
        return body()
    }

    init(_ pasteboard: NSPasteboard = .general, readItems: (() -> [NSPasteboardItem]?)? = nil) throws {
        self.pasteboard = pasteboard
        self.readItems = readItems ?? { pasteboard.pasteboardItems }
        initialChange = pasteboard.changeCount
        guard let snapshot = try Self.snapshot(pasteboard, generation: initialChange, readItems: self.readItems) else {
            throw OwnershipChanged(description: "The clipboard changed before paste. No paste was sent.")
        }
        original = snapshot
    }

    static func readableItems(
        _ reported: [NSPasteboardItem]?, types: @autoclosure () -> [NSPasteboard.PasteboardType]?
    ) throws -> [NSPasteboardItem] {
        // AppKit reports [] for an empty pasteboard and nil on read failure.
        // A missing type list cannot turn that failure into an empty snapshot.
        guard let items = reported, !items.isEmpty || (types() ?? []).isEmpty else {
            throw DriverError(
                "clipboard changed or could not be read before paste; no paste sent", code: .inputUnavailable)
        }
        return items
    }

    private static func contents(of entries: [NSPasteboardItem]) throws -> Contents {
        var items = Contents()
        for item in entries {
            let representations = try item.types.map { type in
                guard let bytes = item.data(forType: type) else {
                    throw DriverError(
                        "current clipboard cannot be fully preserved; no paste sent", code: .inputUnavailable)
                }
                return Representation(type: type, data: bytes)
            }
            items.append(representations)
        }
        return items
    }

    /// Nil is a witnessed ownership change. Retry a failed materialization
    /// once within the same generation, without reacquiring a newer copy.
    private static func snapshot(
        _ board: NSPasteboard, generation: Int, readItems: () -> [NSPasteboardItem]?, expected: Contents? = nil
    ) throws -> Contents? {
        for _ in 0..<2 {
            guard board.changeCount == generation else { return nil }
            guard let items = try? readableItems(readItems(), types: board.types) else { continue }
            // A new advertised type already proves a change, even if the
            // new owner has yet to supply the bytes for that type.
            if let expected, items.map(\.types) != expected.map({ $0.map(\.type) }) { return nil }
            if let contents = try? contents(of: items) {
                return board.changeCount == generation ? contents : nil
            }
        }
        guard board.changeCount == generation else { return nil }
        throw NativeRouteUnavailable(description: "clipboard contents could not be verified")
    }

    /// changeCount is an ownership generation, not a content revision. Another
    /// writer can replace a representation without calling clearContents(), so
    /// retaining the generation alone does not authorize overwriting its copy.
    private func matches(_ contents: Contents, generation: Int) throws -> Bool {
        try Self.snapshot(pasteboard, generation: generation, readItems: readItems, expected: contents) == contents
    }

    /// Scoped input reaches this hook only after the entire paired chord is
    /// ready. Keep the original clipboard visible during a foreground return
    /// and recheck its ownership before the first mutation, even on failure.
    func publishAfterHandoff(_ text: String, handoff: () async throws -> Void, didMutate: () -> Void) async throws {
        try await handoff()
        try RequestDiagnostics.checkCancellation()
        try install(text, didMutate: didMutate)
    }

    func install(
        _ text: String, prepare: ((NSPasteboard.ContentsOptions) -> Int)? = nil, didMutate: () -> Void = {}
    ) throws {
        // Both scoped and desktop receipts follow the actual first mutation,
        // including a successful clear followed by an interrupted write.
        defer { if changedAt != nil { didMutate() } }
        let item = NSPasteboardItem()
        guard item.setString(text, forType: .string), let data = item.data(forType: .string) else {
            throw DriverError("could not prepare clipboard text; no paste sent", code: .inputUnavailable)
        }
        let temporary = [[Representation(type: .string, data: data)]]
        // A single plain representation with exactly these bytes already
        // supplies the requested paste. Multiple items, other formats and
        // even canonically equivalent spellings still require publication.
        if original == temporary {
            guard try matches(original, generation: initialChange) else {
                throw OwnershipChanged(description: "The clipboard changed before paste. No paste was sent.")
            }
            try RequestDiagnostics.checkCancellation()
            ownedChange = initialChange
            ownedContents = original
            return
        }
        // NSPasteboard has no compare-and-swap operation. Check on both sides
        // of our mutations and never adopt a later generation. A simultaneous
        // external write between the check and clear cannot be made atomic.
        // A local shortcut needs no publication of the task to other
        // devices. The next clear ends the option with this generation.
        let prepare = prepare ?? pasteboard.prepareForNewContents(with:)
        ownedChange = try mutate(
            "NSPasteboard.prepareForNewContents", stage: .preparation, matching: original, generation: initialChange,
            checking: RequestDiagnostics.checkCancellation
        ) {
            changedAt = ProcessInfo.processInfo.systemUptime
            return prepare(.currentHostOnly)
        }
        guard let ownedChange else {
            throw OwnershipChanged(description: "The clipboard changed before paste. No paste was sent.")
        }
        ownedContents = []
        let written = try mutate(
            "NSPasteboard.writeObjects", stage: .preparation, matching: [], generation: ownedChange,
            checking: RequestDiagnostics.checkCancellation
        ) {
            pasteboard.writeObjects([item])
        }
        guard let written else {
            throw OwnershipChanged(description: "The clipboard changed before paste. No paste was sent.")
        }
        // Keep the expected content for cleanup even if the next sample
        // fails. Restoration still checks the actual generation and bytes.
        if written || (try? matches(temporary, generation: ownedChange)) == true { ownedContents = temporary }
        guard written else {
            throw DriverError("could not place text on the clipboard; no paste sent", code: .inputUnavailable)
        }
        try validateOwnership()
    }

    func validateOwnership() throws {
        guard let ownedChange, let ownedContents, try matches(ownedContents, generation: ownedChange) else {
            throw OwnershipChanged(
                description: "The clipboard changed before the paste command. No further input was sent.")
        }
    }

    private static let pollInterval: TimeInterval = 0.1

    /// The optional pre-input and post-input reads share the same time
    /// limit per sample. The normal keyboard receiver validation is outside
    /// this budget and remains authoritative even if the observation expires.
    static func sample<T>(by deadline: TimeInterval = .infinity, _ inspect: () throws -> T?) rethrows -> T? {
        let now = ProcessInfo.processInfo.systemUptime
        let limit = min(
            now + pollInterval, deadline, RequestDiagnostics.deadline ?? .infinity,
            RequestDiagnostics.observationBudget?.collectionDeadline ?? .infinity)
        guard !Task.isCancelled, now < limit else { return nil }
        let budget = ObservationBudget(deadline: limit, startedAt: now, boundsAXReads: true)
        return try RequestDiagnostics.$observationBudget.withValue(budget) {
            let result = try inspect()
            return budget.canCollect() ? result : nil
        }
    }

    // Record the actual pasteboard result separately from completion of
    // the key pair. Cancellation can still interrupt the latter.
    private var returnedDuringHold: (
        outcome: RestoreResult, generation: Int, last: Int, started: TimeInterval, ended: TimeInterval
    )?

    private func smallPlain(_ items: Contents) -> Bool {
        guard items.count == 1, let item = items.first, item.count == 1, let value = item.first
        else { return items.isEmpty }
        return value.type == .string && value.data.count <= 64 * 1024
    }

    func finishDuringHold(by deadline: TimeInterval, _ inspect: () -> Bool) {
        let started = ProcessInfo.processInfo.systemUptime
        guard returnedDuringHold == nil, completed == nil, changedAt != nil, !Task.isCancelled,
            let ownedChange, let ownedContents, smallPlain(original), smallPlain(ownedContents),
            started < deadline, pasteboard.changeCount == ownedChange,
            Self.sample(by: deadline, inspect) == true, !Task.isCancelled,
            pasteboard.changeCount == ownedChange, ProcessInfo.processInfo.systemUptime < deadline
        else { return }
        let outcome = restore()
        returnedDuringHold = (outcome, ownedChange, pasteboard.changeCount, started, ProcessInfo.processInfo.systemUptime)
    }

    // Record a completed chord at release, or its actual interrupted
    // prefix during cleanup. Never touch a newer clipboard generation.
    private func finishIfReturned(_ handoff: Handoff) -> RestoreResult? {
        if let completed { return completed }
        guard let early = returnedDuringHold else { return nil }
        return complete(handoff, ownedChange: early.generation, started: early.started, observed: true)
    }

    /// The complete key sequence has been released. A matching local edit
    /// allows handback before the paired input's independent settling timer.
    /// A later copy prevents restoration, but the original editor may
    /// already have applied this paste. The exact observation is independent
    /// of clipboard ownership. If absent, keep the usual handoff.
    func finishAtRelease(_ observeEdit: () -> Bool) {
        guard finishIfReturned(.scopedChordCompleted) == nil, let ownedChange, !Task.isCancelled else { return }
        let started = ProcessInfo.processInfo.systemUptime
        guard Self.sample(observeEdit) == true else { return }
        _ = complete(.scopedChordCompleted, ownedChange: ownedChange, started: started, observed: true)
    }

    /// Reuse the normal poll interval for a receiver that can demonstrate
    /// consumption during the first 500 ms. After release a lost owner gets
    /// only the final sample below. Partial input and unknown receivers incur no extra polls.
    private func observedDuringHandoff(_ inspect: () -> Bool, generation: Int, until limit: TimeInterval) async -> Bool
    {
        while !Task.isCancelled, pasteboard.changeCount == generation {
            if Self.sample(by: limit, inspect) == true { return true }
            guard ProcessInfo.processInfo.systemUptime + Self.pollInterval < limit else { break }
            do { try await pause(for: Self.pollInterval, allowHint: true) } catch { break }
        }
        return false
    }

    /// A notification may advance at most one sample. It never replaces
    /// the exact check, extends the handoff, or restarts a lost lease.
    private func pause(for interval: TimeInterval, allowHint: Bool) async throws {
        let next = ProcessInfo.processInfo.systemUptime + interval
        let timeout = Int(interval * 1000)
        if allowHint, timeout > 0, let waitForEditHint, await waitForEditHint(timeout) {
            self.waitForEditHint = nil
            return
        }
        let remaining = next - ProcessInfo.processInfo.systemUptime
        if remaining > 0 { try await Task.sleep(for: .seconds(remaining)) }
    }

    /// Without a matching native edit, keep the ordinary 500 ms handoff
    /// after posting V, including interrupted or cancelled release. A
    /// modifier-only failure has no consumer to wait for after pair cleanup.
    /// A completed scoped chord gives a deferred consumer up to 1.5 s within
    /// the request deadline. Neither interval proves clipboard consumption.
    func finish(_ handoff: Handoff, observeEdit: (() -> Bool)? = nil) async -> RestoreResult {
        if let result = finishIfReturned(handoff) { return result }
        guard let ownedChange else { return .notUsed }
        let started = ProcessInfo.processInfo.systemUptime
        let deadline = min(started + 1.5, RequestDiagnostics.deadline ?? .infinity)
        let minimum = started + 0.5
        var observed = false
        if handoff == .scopedChordCompleted, let observeEdit {
            observed = await observedDuringHandoff(observeEdit, generation: ownedChange, until: min(minimum, deadline))
        }
        if handoff.mainKeyPosted && !observed {
            let wait = minimum - ProcessInfo.processInfo.systemUptime
            if wait > 0 {
                await withCheckedContinuation { continuation in
                    DispatchQueue.main.asyncAfter(deadline: .now() + wait) { continuation.resume() }
                }
            }
            if handoff == .scopedChordCompleted {
                while !Task.isCancelled {
                    guard ProcessInfo.processInfo.systemUptime < deadline else { break }
                    // Check during the existing ownership polls so a delayed
                    // edit may end the handoff without changing its deadline.
                    if let observeEdit, Self.sample(by: deadline, observeEdit) == true {
                        observed = true
                        break
                    }
                    // After another copy, allow just this one bounded sample
                    // of the original editor. No more polling or board writes.
                    guard pasteboard.changeCount == ownedChange else { break }
                    let remaining = deadline - ProcessInfo.processInfo.systemUptime
                    guard remaining > 0 else { break }
                    do {
                        try await pause(for: min(remaining, Self.pollInterval), allowHint: observeEdit != nil)
                    } catch { break }
                }
            }
        }
        return complete(handoff, ownedChange: ownedChange, started: started, observed: observed)
    }

    private func complete(_ handoff: Handoff, ownedChange: Int, started: TimeInterval, observed: Bool) -> RestoreResult
    {
        let outcome = returnedDuringHold?.outcome ?? restore()
        editObserved = observed
        completed = outcome
        let ended = returnedDuringHold?.ended ?? ProcessInfo.processInfo.systemUptime
        NativeInputActivity.current?.recordClipboardHandoff(
            handoff, original: initialChange, temporary: ownedChange,
            lastObserved: returnedDuringHold?.last ?? pasteboard.changeCount,
            ownershipIntervalMs: changedAt.map { (ended - $0) * 1000 } ?? 0, handoffIntervalMs: (ended - started) * 1000,
            restoration: outcome, editObserved: observed)
        return outcome
    }

    /// The optional writer allows a named-board test to reproduce service write
    /// failure; ordinary paste operations always use NSPasteboard.writeObjects.
    @discardableResult func restore(writeItems: (([NSPasteboardItem]) -> Bool)? = nil) -> RestoreResult {
        do { return try restoreChecked(writeItems: writeItems) }
        catch { return .failed }
    }

    private func restoreChecked(writeItems: (([NSPasteboardItem]) -> Bool)?) throws -> RestoreResult {
        guard let ownedChange, let ownedContents, try matches(ownedContents, generation: ownedChange) else {
            return .ownershipLost
        }
        // A matching board was still checked before both downs and at
        // handoff. We never changed its owner, so there is nothing to write.
        if changedAt == nil {
            self.ownedChange = nil
            self.ownedContents = nil
            return .unchanged
        }
        var items = [NSPasteboardItem]()
        for representations in original {
            let item = NSPasteboardItem()
            for representation in representations {
                guard item.setData(representation.data, forType: representation.type) else { return .failed }
            }
            items.append(item)
        }
        // Preparing every representation first avoids clearing the temporary
        // clipboard and only then discovering an unrepresentable original item.
        self.ownedChange = nil
        self.ownedContents = nil
        let cleared = try mutate(
            "NSPasteboard.clearContents", stage: .cleanup, matching: ownedContents, generation: ownedChange
        ) { pasteboard.clearContents() }
        guard let restoreChange = cleared else { return .ownershipLost }
        if items.isEmpty { return try matches([], generation: restoreChange) ? .restored : .ownershipLost }
        let written = try mutate("NSPasteboard.writeObjects", stage: .cleanup, matching: [], generation: restoreChange) {
            writeItems?(items) ?? pasteboard.writeObjects(items)
        }
        guard let written, pasteboard.changeCount == restoreChange else { return .ownershipLost }
        guard written else { return .failed }
        guard try matches(original, generation: restoreChange) else { return .ownershipLost }
        return .restored
    }
}
