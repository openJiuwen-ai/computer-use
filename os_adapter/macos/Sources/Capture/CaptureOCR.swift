// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import CryptoKit
import Foundation
import ImageIO
import Vision

/// OCR evidence from the exact encoded image. Recognition never changes the
/// pixels or their coordinate mapping; an unavailable result is explicit.
enum CaptureOCR {
    private static let maxLines = 64
    private static let maxUnits = 8192
    private static let maxLineUnits = 256

    // One immutable result crosses from Vision's queue to the AppKit owner.
    private final class OCRValue: @unchecked Sendable {
        let value: [String: Any]
        init(_ value: [String: Any]) { self.value = value }

        var recognized: Bool {
            let status = value["status"] as? String
            return status == "complete" || status == "partial"
        }

        func wire(includeConfidence: Bool) -> [String: Any] {
            guard !includeConfidence, let lines = value["lines"] as? [[String: Any]] else { return value }
            var legacy = value
            legacy["lines"] = lines.map { $0.filter { $0.key != "confidence" } }
            return legacy
        }
    }

    /// Owned by a single native session. The recognition policy (request type,
    /// language detection and correction) is fixed for the lifetime of a reader.
    /// Never keep the image, capture ID, delivery map or AX filtering in a result.
    @MainActor final class Reader {
        typealias Decode = @Sendable (String) -> Data?
        typealias Recognize = @Sendable (Data, Int, Int, NativeMetrics?) -> [String: Any]

        private struct Key: Equatable {
            let instance, root, scope: String
            let windowID: CGWindowID
            let frame: CGRect
            let width, height: Int
            let digest: SHA256.Digest
        }

        private let queue = DispatchQueue(label: "computer-use.capture.vision", qos: .userInitiated)
        private let budget: TimeInterval?
        private let lifetime: TimeInterval
        private let decoder: Decoder
        private let recognize: Recognize
        // Keep the most recent job and at most one completed result from
        // another window. A retained result holds no pixels or input map.
        private var recent: [(key: Key, job: Job, expires: DispatchTime)] = []
        private var expiryScheduled = false
        private var submitted = false

        init(
            budget: TimeInterval? = nil, lifetime: TimeInterval = 10,
            decode: @escaping Decode = { Data(base64Encoded: $0) },
            recognize: @escaping Recognize = CaptureOCR.recognize
        ) {
            self.budget = budget
            self.lifetime = lifetime
            self.decoder = Decoder(decode)
            self.recognize = recognize
        }

        func read(
            instance: String, root: String, scope: String, windowID: CGWindowID, frame: CGRect,
            base64: String, width: Int, height: Int, includeConfidence: Bool
        ) async throws -> [String: Any] {
            try RequestDiagnostics.checkCancellation()
            let measure = RequestDiagnostics.metrics?.start(.captureOCR)
            defer { measure?.end() }
            // Optional OCR shares the original capture deadline and leaves the
            // existing encoding and delivery reserve intact.
            func remaining() -> TimeInterval {
                let maximum = budget ?? .infinity
                guard let limit = RequestDiagnostics.observationBudget else { return maximum }
                return min(maximum, limit.collectionDeadline - limit.clock())
            }
            func expired() -> [String: Any] {
                RequestDiagnostics.metrics?.count(.ocrBudgetExhausted)
                return unavailable("capture budget exhausted before recognition; pixels remain available")
            }
            guard remaining() > 0 else { return expired() }
            let job: Job
            let wait: TimeInterval
            // Each caller verifies its own bytes, but only a new job needs
            // them after this scope. A join must release its copy before wait.
            do {
                let preparing = RequestDiagnostics.metrics?.start(.captureOCRPrepare)
                defer { preparing?.end() }
                let prepared = try await decoder.prepare(base64)
                try RequestDiagnostics.checkCancellation()
                guard let (data, digest) = prepared else { return unavailable("captured PNG payload is invalid") }
                let available = remaining()
                guard available > 0 else { return expired() }
                let key = Key(instance: instance, root: root, scope: scope, windowID: windowID, frame: frame,
                              width: width, height: height, digest: digest)
                let now = DispatchTime.now()
                if let hit = recent.first(where: {
                    $0.key == key && $0.expires > now && $0.job.result?.recognized != false
                }) {
                    job = hit.job
                    RequestDiagnostics.metrics?.count(job.result == nil ? .ocrJoined : .ocrReuse)
                } else {
                    RequestDiagnostics.metrics?.count(.ocrRecognition)
                    // The first Vision request also initializes its recognizer.
                    // A caller joining that same job shares its cold limit, but
                    // still owns its own shorter collection deadline.
                    let limit = budget ?? (submitted ? 0.8 : 1.6)
                    if !submitted { RequestDiagnostics.metrics?.count(.ocrInitialRecognition) }
                    submitted = true
                    job = Job(queue: queue, data: data, width: width, height: height,
                              waitLimit: limit, recognize: recognize)
                    // Never keep a superseded queue entry, a failed result, or
                    // another revision of the same window. A different window
                    // may repaint repeatedly before this caller switches back.
                    let previous = recent.first {
                        $0.key.windowID != windowID && $0.expires > now
                            && $0.job.accepted && $0.job.result?.recognized == true
                    }
                    recent = [(key, job, .now() + lifetime)]
                    if let previous { recent.append(previous) }
                    scheduleExpiry()
                }
                wait = min(available, job.waitLimit)
            }
            let value = await job.wait(budget: wait)
            do {
                try RequestDiagnostics.checkCancellation()
            } catch {
                if job.abandoned { recent.removeAll { $0.job === job } }
                throw error
            }
            // A caller timeout is never cached. A successful late result can
            // still serve the next image if its exact key remains current.
            job.accepted = true
            guard let value else {
                RequestDiagnostics.metrics?.count(.ocrTimeout)
                if !job.started { RequestDiagnostics.metrics?.count(.ocrQueueTimeout) }
                return unavailable("recognition exceeded the \(Int(wait * 1000)) ms budget; pixels remain available")
            }
            if let index = recent.firstIndex(where: { $0.job === job }) {
                let entry = recent.remove(at: index)
                if value.recognized { recent.insert((entry.key, job, .now() + lifetime), at: 0) }
            }
            return value.wire(includeConfidence: includeConfidence)
        }

        // Only one weak timer per session, even during continuous captures.
        // A successful read moves the cutoff; failed/cancelled waits do not.
        private func scheduleExpiry() {
            guard !expiryScheduled, let deadline = recent.map(\.expires).min() else { return }
            expiryScheduled = true
            DispatchQueue.main.asyncAfter(deadline: deadline) { [weak self] in
                guard let self else { return }
                expiryScheduled = false
                recent.removeAll { $0.expires <= .now() }
                scheduleExpiry()
            }
        }

        // Concurrent callers can all be joining one Vision request. Avoid
        // decoding a full batch of temporary PNG buffers simultaneously.
        private actor Decoder {
            private let decode: Decode
            init(_ decode: @escaping Decode) { self.decode = decode }

            func prepare(_ base64: String) throws -> (Data, SHA256.Digest)? {
                try RequestDiagnostics.checkCancellation()
                guard let data = decode(base64) else { return nil }
                return (data, SHA256.hash(data: data))
            }
        }

        /// A serial queue bounds active Vision work. The queued block holds
        /// pixels weakly, so replacing or cancelling a queued frame releases it
        /// even while an earlier Vision request is finishing.
        @MainActor private final class Job {
            private final class Payload: Sendable {
                let data: Data
                init(_ data: Data) { self.data = data }
            }

            private var payload: Payload?
            private var waiters = [UUID: CheckedContinuation<OCRValue?, Never>]()
            private(set) var result: OCRValue?
            private(set) var started = false
            let waitLimit: TimeInterval
            var accepted = false
            var abandoned: Bool { !accepted && waiters.isEmpty }

            init(
                queue: DispatchQueue, data: Data, width: Int, height: Int, waitLimit: TimeInterval,
                recognize: @escaping Recognize
            ) {
                self.waitLimit = waitLimit
                let pixels = Payload(data)
                payload = pixels
                let queued = ProcessInfo.processInfo.systemUptime
                queue.async { [weak self, weak pixels, weak metrics = RequestDiagnostics.metrics] in
                    guard let pixels else { return }
                    let start = ProcessInfo.processInfo.systemUptime
                    DispatchQueue.main.async { [weak self, weak metrics] in
                        self?.started = true
                        metrics?.record(.captureOCRQueue, since: queued, until: start)
                    }
                    let value = autoreleasepool { OCRValue(recognize(pixels.data, width, height, metrics)) }
                    DispatchQueue.main.async { [weak self] in
                        guard let self else { return }
                        payload = nil
                        result = value
                        for waiter in waiters.values { waiter.resume(returning: value) }
                        waiters.removeAll()
                    }
                }
            }

            func wait(budget: TimeInterval) async -> OCRValue? {
                if let result { return result }
                let id = UUID()
                return await withTaskCancellationHandler {
                    await withCheckedContinuation { continuation in
                        waiters[id] = continuation
                        DispatchQueue.main.asyncAfter(deadline: .now() + budget) { [weak self] in
                            self?.waiters.removeValue(forKey: id)?.resume(returning: nil)
                        }
                    }
                } onCancel: {
                    DispatchQueue.main.async { [weak self] in
                        self?.waiters.removeValue(forKey: id)?.resume(returning: nil)
                    }
                }
            }
        }
    }

    static func readingOrder(_ observations: [VNRecognizedTextObservation]) -> [VNRecognizedTextObservation] {
        // Comparing each pair with a tolerance can create cycles. Anchor
        // each row to its highest top edge before sorting it left to right.
        var ordered = observations.sorted { $0.boundingBox.maxY > $1.boundingBox.maxY }
        var start = 0
        while start < ordered.count {
            let top = ordered[start].boundingBox.maxY
            var end = start + 1
            while end < ordered.count, top - ordered[end].boundingBox.maxY <= 0.01 { end += 1 }
            if end > start + 1 {
                ordered[start..<end].sort { $0.boundingBox.minX < $1.boundingBox.minX }
            }
            start = end
        }
        return ordered
    }

    private static func recognize(_ data: Data, width: Int, height: Int, metrics: NativeMetrics?) -> [String: Any] {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil),
            let image = CGImageSourceCreateImageAtIndex(source, 0, nil)
        else { return unavailable("captured PNG could not be decoded for recognition") }
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = true
        if #available(macOS 13.0, *) { request.automaticallyDetectsLanguage = true }
        do {
            let handler = VNImageRequestHandler(cgImage: image, options: [:])
            // An over-budget request may close diagnostics before perform
            // returns. Distinguish reaching Vision from waiting for the queue.
            DispatchQueue.main.async { [weak metrics] in metrics?.count(.ocrVisionStarted) }
            let start = ProcessInfo.processInfo.systemUptime
            defer {
                let end = ProcessInfo.processInfo.systemUptime
                DispatchQueue.main.async { [weak metrics] in
                    metrics?.record(.captureOCRVision, since: start, until: end)
                }
            }
            try handler.perform([request])
        } catch {
            return unavailable(String(describing: error))
        }
        let observations = readingOrder(request.results ?? [])
        var lines: [[String: Any]] = []
        var truncated = false
        var units = 0
        for observation in observations {
            if lines.count == maxLines || units >= maxUnits {
                truncated = true
                break
            }
            guard let candidate = observation.topCandidates(1).first else { continue }
            var text = candidate.string
            guard !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { continue }
            let limit = min(maxLineUnits, maxUnits - units)
            if text.utf16.count > limit {
                text = truncate(text, toUTF16: limit)
                truncated = true
            }
            if text.isEmpty {
                truncated = true
                continue
            }
            let box = observation.boundingBox
            let x = max(0, box.minX * Double(width))
            let y = max(0, (1 - box.maxY) * Double(height))
            let right = min(Double(width), box.maxX * Double(width))
            let bottom = min(Double(height), (1 - box.minY) * Double(height))
            guard x.isFinite, y.isFinite, right.isFinite, bottom.isFinite, right > x, bottom > y else {
                truncated = true
                continue
            }
            lines.append([
                "text": text, "confidence": Double(candidate.confidence),
                "rect": ["x": x, "y": y, "width": right - x, "height": bottom - y]
            ])
            units += text.utf16.count
        }
        let language = request.recognitionLanguages.first ?? "auto"
        return [
            "source": "macOSVision", "status": truncated ? "partial" : "complete", "language": language,
            "lines": lines, "truncated": truncated
        ]
    }

    private static func truncate(_ text: String, toUTF16 limit: Int) -> String {
        guard limit > 0 else { return "" }
        var used = 0
        var end = text.startIndex
        for index in text.indices {
            let width = String(text[index]).utf16.count
            if used + width > limit { break }
            used += width
            end = text.index(after: index)
        }
        return String(text[..<end])
    }

    private static func unavailable(_ reason: String) -> [String: Any] {
        let text = reason.isEmpty ? "recognition unavailable" : reason
        let bounded = truncate(text, toUTF16: 512)
        return [
            "source": "macOSVision", "status": "unavailable", "language": NSNull(),
            "lines": [[String: Any]](), "truncated": false, "reason": bounded
        ]
    }
}
