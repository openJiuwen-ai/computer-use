// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Track owned preview streams across app layouts and viewer handoffs until their system stop completes.
@MainActor final class PreviewStreamLifetimes {
    private final class Entry {
        let stream: any WindowSharingStream
        let start: Task<Void, Error>
        var stop: Task<Void, Never>?

        init(_ stream: any WindowSharingStream, start: Task<Void, Error>) {
            self.stream = stream
            self.start = start
        }
    }

    private let starts = ScreenCaptureReply.Starts()
    private var entries = [ObjectIdentifier: Entry]()

    var isEmpty: Bool { starts.isEmpty && entries.isEmpty }

    func start(_ stream: any WindowSharingStream) async throws {
        try Task.checkCancellation()
        let id = ObjectIdentifier(stream)
        // Switching viewers cancels its follower. Keep the start reply so that retirement
        // can stop the exact stream, including a start already submitted to the system.
        let start = Task { try await starts.start(stream) }
        let entry = Entry(stream, start: start)
        entries[id] = entry
        do { try await start.value }
        catch {
            if entries[id] === entry { entries.removeValue(forKey: id) }
            throw error
        }
    }

    func ended(_ stream: any WindowSharingStream) {
        starts.ended(stream)
        entries.removeValue(forKey: ObjectIdentifier(stream))
    }

    func stop(_ stream: any WindowSharingStream) {
        let id = ObjectIdentifier(stream)
        guard let entry = entries[id], entry.stop == nil else { return }
        entry.stop = Task {
            guard (try? await entry.start.value) != nil, entries[id] === entry else { return }
            do {
                try await ScreenCaptureReply.stop(stream)
                entries.removeValue(forKey: id)
            } catch {
                // Retain the exact stream so close can retry an unconfirmed stop.
                entry.stop = nil
            }
        }
    }

    func finish() async -> Bool {
        let pending = entries.values.compactMap(\.stop)
        for task in pending { await task.value }
        let remaining = Array(entries.values)
        for entry in remaining { stop(entry.stream) }
        for entry in remaining { await entry.stop?.value }
        _ = await starts.finish()
        return isEmpty
    }
}
