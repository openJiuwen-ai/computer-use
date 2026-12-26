// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// The existing wire method set, independent of a live executor instance.
enum NativeMethods {
    static let values: Set<String> = ["prepareOpenPanel", "observeOpenPanel", "cancelOpenPanel", "begin", "locatePoint", "dragState", "inspect", "capture", "prepareObservation", "reopenApplication", "execute", "finish", "finishForegroundReturn", "endActivityScope", "compactActivityScope", "frameStream"]
}
