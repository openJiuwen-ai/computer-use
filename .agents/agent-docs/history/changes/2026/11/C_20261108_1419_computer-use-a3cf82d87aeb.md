---
topics: ["agent-integration"]
sources: ["git:computer-use:a3cf82d87aebefdcbd644eca0bb9a702a7645802", "git:computer-use:57cabf1cdf90cc47cf53c8d35ef82e0e11d31ecc"]
---

# SDK · Advertise MCP points only beside their delivered coordinate map 等 2 项

2026-11-08 的本地开发引用。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `interface_adapter/mcp`、`computer_use_engine/client`、`tests/unit_tests`。

## Advertise MCP points only beside their delivered coordinate map

2026-11-08T14:19+08:00 · `a3cf82d87aebefdcbd644eca0bb9a702a7645802`

A single response can show a chooser and a later composite containing the same window. Reconcile each image’s point hints against the acknowledged delivery state without changing the captured pixels, equivalent output reuse, or native input.
Verify the recorded Inkscape layout red at 301e13d, and all 2037 unit tests green.

源码或验证入口 `interface_adapter/mcp/runtime.py`、`computer_use_engine/client/images.py`、`interface_adapter/mcp/instructions.py`、`tests/unit_tests/mcp/test_app_image_alias_delivery.py`。

## Apply the MCP host global input ceiling to new SDK sessions

2026-11-08T19:39+08:00 · `57cabf1cdf90cc47cf53c8d35ef82e0e11d31ecc`

An imported Computer could negotiate global input even when the MCP worker started with global input disabled. Apply the host ceiling at worker bootstrap and intersect it with each Computer setting, including normal helper-thread construction.
The real worker regression fails on 2773198 only with the ceiling disabled. The candidate passes 83 targeted Python tests and 8 subtests without issuing native input.

源码或验证入口 `interface_adapter/mcp/runtime.py`、`computer_use_engine/client/host.py`、`interface_adapter/mcp/instructions.py`、`computer_use_engine/client/computer.py` 等。

[同月目录](INDEX.md)
