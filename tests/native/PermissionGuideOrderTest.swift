// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Compile with DesktopPermission.swift and PermissionGuide.swift.
func diagnose(_ message: String) {}

@main struct PermissionGuideOrderTest {
    static func main() {
        var order = PermissionGuideOrder()
        precondition(order.placement(guideIndex: nil, settingsIndex: 1) == .show, "show a hidden guide explicitly")
        precondition(order.placement(guideIndex: nil, settingsIndex: 1) == .keep, "polling must not reorder the guide")
        order.refresh()
        precondition(order.placement(guideIndex: 0, settingsIndex: 2) == .keep, "already above Settings")
        order.refresh()
        precondition(order.placement(guideIndex: 2, settingsIndex: 1) == .raise, "only raise a visible guide")
        precondition(order.placement(guideIndex: 2, settingsIndex: 1) == .keep, "repair just once")
        order.refresh()
        precondition(order.placement(guideIndex: nil, settingsIndex: 1) == .show, "show again after a Space switch")
    }
}
