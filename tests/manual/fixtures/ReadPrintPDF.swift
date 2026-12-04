// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import PDFKit

guard CommandLine.arguments.count == 2,
    let document = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[1])),
    document.pageCount > 0
else {
    FileHandle.standardError.write(Data("No readable route PDF was found.\n".utf8))
    exit(1)
}

for index in 0..<document.pageCount {
    if let text = document.page(at: index)?.string {
        print(text)
    }
}
