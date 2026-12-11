---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-MCP150-01-bridge-management-root.md"]
---

# VMSETUP-MCP150-01：验收桥stage将MANAGEMENT_ROOT误改到run/client

原始问题快照 `VMSETUP-MCP150-01-bridge-management-root`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

状态：manager已更正并后续真实验收完成；属于宿主运输准备问题，priority: null，不是SDK/MCP回执代码退化。

2026-10-30 mcp-real150-c641-01，manager派发的vm_mcp_session.py首次启动在client.initialize前SSH因config文件缺失exit1。只读检查run/client只有该py，没有ssh_config；源桥初始MANAGEMENT_ROOT错误指向run/client。manager确认stage正则同时匹配ROOT子串，已修正到标准workspaces/vms/macos-20261029/worker-02。原source/driver/flags未改，新连接仍在原T0+600预算内，不重置租约，不是输入重放。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-MCP150-01-bridge-management-root.md`。

[同月目录](INDEX.md)
