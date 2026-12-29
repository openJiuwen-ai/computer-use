// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation

/// A session may publish native facts to a bounded stream. There is no delegate,
/// request handle, mutable reply, or return channel from its reader.
@MainActor final class NativePointerActivity {
    @TaskLocal static var current: Operation?
    struct Window: Codable, Sendable {
        let id: CGWindowID
        let pid: pid_t
        let frame: CGRect
    }

    enum Event: Sendable {
        case task
        case observation(Data)
        case window(UInt64, Window)
        case begin(UInt64, kind: String, key: String?, global: Bool, button: String, count: Int, direction: String?)
        case target(UInt64, String, Window?)
        case posted(UInt64, CGEventType, CGPoint, Window?, String, Int)
        case held(UInt64, CGEventType, CGPoint, Window?)
        case released(UInt64, CGPoint, Window?, String?)
        case finish(UInt64, Bool)
        case stop(UInt64)
    }

    private let output: AsyncStream<Event>.Continuation?
    private var generation: UInt64 = 0

    init(_ output: AsyncStream<Event>.Continuation? = nil) { self.output = output }
    deinit { output?.finish() }

    func begin(_ kind: String, parameters options: [String: Any], global: Bool) -> Operation? {
        guard let output else { return nil }
        generation &+= 1
        let key = kind == "key" ? options["key"] as? String : nil
        output.yield(.begin(
            generation, kind: kind, key: key.flatMap { $0.count > 1 ? $0 : nil },
            global: global, button: options["button"] as? String ?? "left",
            count: options["count"] as? Int ?? 1, direction: options["direction"] as? String))
        return Operation(output, generation: generation)
    }

    func observe(_ window: Window) { output?.yield(.window(generation, window)) }
    func published(_ line: Data) { output?.yield(.observation(line)) }
    func stop() { output?.yield(.stop(generation)) }
    func shutdown() { output?.finish() }

    @MainActor final class Operation {
        private let output: AsyncStream<Event>.Continuation
        private let generation: UInt64
        private var succeeded = true
        var heldWindow: Window?

        init(_ output: AsyncStream<Event>.Continuation, generation: UInt64) {
            self.output = output
            self.generation = generation
        }

        func target(_ reference: String, window: Window?) {
            output.yield(.target(generation, reference, window))
        }

        func posted(_ type: CGEventType, at point: CGPoint, window: Window?, kind: String, count: Int) {
            output.yield(.posted(generation, type, point, window, kind, count))
        }

        func heldEvent(_ type: CGEventType, at point: CGPoint) {
            output.yield(.held(generation, type, point, heldWindow))
        }

        func ended(at point: CGPoint, dispatch: String?) {
            output.yield(.released(generation, point, heldWindow, dispatch))
        }

        func recordOutcome(success: Bool) { succeeded = success }
        func finish(success: Bool) { output.yield(.finish(generation, success && succeeded)) }
    }
}
