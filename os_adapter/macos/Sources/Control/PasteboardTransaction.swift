// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// A single explicit paste temporarily owns the clipboard. Materialize every
/// existing representation before changing it; preserve detected later copies.
@MainActor final class PasteboardTransaction {
    enum RestoreResult { case notUsed, restored, ownershipLost, failed }
    enum Handoff { case unposted, chordStarted, scopedChordCompleted }

    // AppKit uses the order of conforming types when choosing a representation.
    private struct Representation: Equatable {
        let type: NSPasteboard.PasteboardType
        let data: Data
    }
    private typealias Contents = [[Representation]]
    private let pasteboard: NSPasteboard
    private let original: Contents
    private let initialChange: Int
    private var ownedChange: Int?
    private var ownedContents: Contents?

    private func mutate<T>(_ mechanism: String, stage: NativeInputActivity.Stage, _ body: () -> T) throws -> T {
        let effect = NativeInputActivity.begin(
            device: .clipboard, transport: .clipboard, mechanism: mechanism, stage: stage)
        try NativeIsolatedDesktop.requireCurrent(recording: effect)
        let result = body()
        effect?.returned()
        return result
    }

    private func clear(_ stage: NativeInputActivity.Stage) throws -> Int {
        if NativeIsolatedDesktop.isConfigured {
            return try mutate("NSPasteboard.prepareForNewContents.currentHostOnly", stage: stage) {
                pasteboard.prepareForNewContents(with: .currentHostOnly)
            }
        }
        return try mutate("NSPasteboard.clearContents", stage: stage) { pasteboard.clearContents() }
    }

    init(_ pasteboard: NSPasteboard = .general) throws {
        self.pasteboard = pasteboard
        initialChange = pasteboard.changeCount
        original = try Self.contents(of: pasteboard)
        guard pasteboard.changeCount == initialChange else {
            throw DriverError(
                "clipboard changed or could not be read before paste; no paste sent", code: .inputUnavailable)
        }
    }

    private static func contents(of pasteboard: NSPasteboard) throws -> Contents {
        var items = Contents()
        for item in pasteboard.pasteboardItems ?? [] {
            let representations = try item.types.map { type in
                guard let bytes = item.data(forType: type) else {
                    throw DriverError(
                        "current clipboard cannot be fully preserved; no paste sent", code: .inputUnavailable)
                }
                return Representation(type: type, data: bytes)
            }
            items.append(representations)
        }
        guard !items.isEmpty || (pasteboard.types ?? []).isEmpty else {
            throw DriverError(
                "clipboard changed or could not be read before paste; no paste sent", code: .inputUnavailable)
        }
        return items
    }

    /// changeCount is an ownership generation, not a content revision. Another
    /// writer can replace a representation without calling clearContents(), so
    /// retaining the generation alone does not authorize overwriting its copy.
    private func matches(_ contents: Contents, generation: Int) -> Bool {
        guard pasteboard.changeCount == generation, let current = try? Self.contents(of: pasteboard),
            current == contents
        else { return false }
        return pasteboard.changeCount == generation
    }

    func install(_ text: String, onMutation: () -> Void = {}) throws {
        let item = NSPasteboardItem()
        guard item.setString(text, forType: .string), let data = item.data(forType: .string) else {
            throw DriverError("could not prepare clipboard text; no paste sent", code: .inputUnavailable)
        }
        let temporary = [[Representation(type: .string, data: data)]]
        guard matches(original, generation: initialChange) else {
            throw DriverError("clipboard changed before paste; no paste sent", code: .inputUnavailable)
        }
        // NSPasteboard has no compare-and-swap operation. Check on both sides
        // of our mutations and never adopt a later generation. A simultaneous
        // external write between the check and clear cannot be made atomic.
        ownedChange = try clear(.preparation)
        ownedContents = []
        onMutation()
        try validateOwnership()
        let written = try mutate("NSPasteboard.writeObjects", stage: .preparation) { pasteboard.writeObjects([item]) }
        if let ownedChange, matches(temporary, generation: ownedChange) { ownedContents = temporary }
        guard written, ownedContents == temporary else {
            throw DriverError("could not place text on the clipboard; no paste sent", code: .inputUnavailable)
        }
        try validateOwnership()
    }

    func validateOwnership() throws {
        guard let ownedChange, let ownedContents, matches(ownedContents, generation: ownedChange) else {
            throw DriverError(
                "clipboard changed before the paste command; no further input sent", code: .inputUnavailable,
                next: "inspect the target before deciding whether to paste again")
        }
    }

    /// Keep the ordinary 500 ms handoff after any posted chord input, including
    /// partial or cancelled input. A completed scoped chord gives a deferred
    /// consumer up to 1.5 s, within the existing request deadline. Neither
    /// interval proves that the recipient read the clipboard.
    func finish(_ handoff: Handoff) async -> RestoreResult {
        guard let ownedChange else { return .notUsed }
        if handoff != .unposted {
            let started = ProcessInfo.processInfo.systemUptime
            await withCheckedContinuation { continuation in
                DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(500)) { continuation.resume() }
            }
            if handoff == .scopedChordCompleted {
                let deadline = min(started + 1.5, RequestDiagnostics.deadline ?? .infinity)
                while !Task.isCancelled, pasteboard.changeCount == ownedChange {
                    let remaining = deadline - ProcessInfo.processInfo.systemUptime
                    guard remaining > 0 else { break }
                    do { try await Task.sleep(for: .seconds(min(remaining, 0.1))) }
                    catch { break }
                }
            }
        }
        return restore()
    }

    /// The optional writer allows a named-board test to reproduce service write
    /// failure; ordinary paste operations always use NSPasteboard.writeObjects.
    @discardableResult func restore(writeItems: (([NSPasteboardItem]) -> Bool)? = nil) -> RestoreResult {
        guard let ownedChange, let ownedContents, matches(ownedContents, generation: ownedChange) else {
            return .ownershipLost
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
        guard matches(ownedContents, generation: ownedChange) else { return .ownershipLost }
        self.ownedChange = nil
        self.ownedContents = nil
        guard let restoreChange = try? clear(.cleanup) else { return .failed }
        guard matches([], generation: restoreChange) else { return .ownershipLost }
        if items.isEmpty { return .restored }
        let written = try? mutate("NSPasteboard.writeObjects", stage: .cleanup) {
            writeItems?(items) ?? pasteboard.writeObjects(items)
        }
        guard pasteboard.changeCount == restoreChange else { return .ownershipLost }
        guard written == true else { return .failed }
        guard matches(original, generation: restoreChange) else { return .ownershipLost }
        return .restored
    }
}
