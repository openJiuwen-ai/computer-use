// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import CoreGraphics

enum DesktopPermission: String, CaseIterable {
    case accessibility, screenCapture, postEvents

    var granted: Bool {
        switch self {
        case .accessibility: AXIsProcessTrusted()
        case .screenCapture: CGPreflightScreenCaptureAccess()
        case .postEvents: CGPreflightPostEventAccess()
        }
    }
}
