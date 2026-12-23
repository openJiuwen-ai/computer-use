// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Lossless transport over a *newly encoded* ordinary observation. The one
/// retained frame is never an input to acquisition, identity or dispatch.
/// Only an explicit acknowledgement can select a base after cancellation,
/// interleaved reads or dropped responses.
final class NativeObservationDelta {
    private struct Frame {
        let id: Int64
        let session: String
        let roots: [String]
        let data: Data
        let ranges: [String: Range<Int>]
    }
    private var last: Frame?

    func encode(
        _ line: Data, observation: NativeObservationEncoding.Publication, ranges: [Range<Int>], id: Int64,
        session: String, version: Int
    ) -> Data {
        guard let base = observation.observationBase else { return line }
        let size = line.count - 1  // The JSONL terminator is outside both frames.
        guard (128 * 1024...16 << 20).contains(size), line.startIndex == 0, line.last == 10,
            ranges.count == observation.nodes.count
        else {
            last = nil
            return line
        }
        let previous = last
        var index = [String: Range<Int>]()
        var end = 0
        for (node, range) in zip(observation.nodes, ranges) {
            guard range.lowerBound >= end, range.upperBound <= size else {
                last = nil
                return line
            }
            index[node.id] = range
            end = range.upperBound
        }
        last = Frame(id: id, session: session, roots: observation.roots, data: line, ranges: index)
        guard let previous, base > 0, previous.id == base, previous.session == session,
            previous.roots == observation.roots
        else { return line }

        // A node can move, or keep its fields while a metadata index
        // changes. Match exact bytes in bounded blocks at that node only.
        // All pool contents, new objects and the new read stamp are literal.
        var matches = [(new: Range<Int>, start: Int)]()
        var saved = 0
        line.withUnsafeBytes { (fresh: UnsafeRawBufferPointer) in
            previous.data.withUnsafeBytes { (old: UnsafeRawBufferPointer) in
                guard let currentBytes = fresh.baseAddress, let previousBytes = old.baseAddress else { return }
                for (node, range) in zip(observation.nodes, ranges) {
                    guard let source = previous.ranges[node.id] else { continue }
                    let common = min(range.count, source.count)
                    var offset = 0
                    while offset < common, matches.count < 8192 {
                        let length = min(common - offset, 512)
                        let start = range.lowerBound + offset
                        let prior = source.lowerBound + offset
                        if memcmp(currentBytes + start, previousBytes + prior, length) == 0 {
                            if let last = matches.last, last.new.upperBound == start,
                                last.start + last.new.count == prior
                            {
                                matches[matches.count - 1].new = last.new.lowerBound..<(start + length)
                            } else {
                                matches.append((start..<(start + length), prior))
                            }
                            saved += length
                        }
                        offset += length
                    }
                }
            }
        }
        guard saved >= size / 2 else { return line }
        var literal = Data(capacity: size - saved)
        var copies = [[Int]]()
        var cursor = 0
        for match in matches {
            let start = match.new.lowerBound
            literal.append(line[cursor..<start])
            copies.append([start - cursor, match.start, match.new.count])
            cursor = match.new.upperBound
        }
        literal.append(line[cursor..<size])
        let result: [String: Any] = [
            "kind": "macosObservationDelta", "base": base, "copies": copies, "literal": literal.base64EncodedString(),
            "size": size
        ]
        guard
            var encoded = try? JSONSerialization.data(
                withJSONObject: ["id": id, "version": version, "session": session, "result": result],
                options: [.sortedKeys, .withoutEscapingSlashes]), encoded.count < size
        else { return line }
        encoded.append(10)
        return encoded
    }
}
