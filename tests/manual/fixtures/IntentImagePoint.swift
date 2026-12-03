// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import ImageIO
import Vision

enum ImagePointError: Error { case invalidImage, ambiguousOrMissingLabel, unexpectedFieldLayout }
let wanted = CommandLine.arguments[1]
let pixels = FileHandle.standardInput.readDataToEndOfFile()
guard let source = CGImageSourceCreateWithData(pixels as CFData, nil),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { throw ImagePointError.invalidImage }
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
try VNImageRequestHandler(cgImage: image).perform([request])
// B2 is the blank right-hand field on the same row as the protected A1 value.
let label = wanted == "B2" ? "guard target" : wanted
let fileLabel = CommandLine.arguments.contains("--file-label")
let matches = (request.results ?? []).compactMap { observation -> CGRect? in
    guard let text = observation.topCandidates(1).first else { return nil }
    if text.string == label { return observation.boundingBox }
    // Vision can include the file icon as a leading bullet. Use the bounds of the filename alone.
    guard fileLabel, let range = text.string.range(of: label, options: [.anchored, .backwards]),
          text.string[..<range.lowerBound].allSatisfy({ !$0.isLetter && !$0.isNumber }) else { return nil }
    return (try? text.boundingBox(for: range))?.boundingBox
}
guard matches.count == 1, let bounds = matches.first else { throw ImagePointError.ambiguousOrMissingLabel }
if wanted == "B2" && bounds.maxX >= 0.5 { throw ImagePointError.unexpectedFieldLayout }
let x = wanted == "B2" ? 0.72 : bounds.midX
let point = [Int((x * CGFloat(image.width)).rounded()), Int(((1 - bounds.midY) * CGFloat(image.height)).rounded())]
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: point))
