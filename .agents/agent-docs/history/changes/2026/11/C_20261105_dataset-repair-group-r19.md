---
topics: ["input-routing"]
relations:
  related: ["C_20261102_1312_cua-programmatic-toolkit-cc071ad9d447", "C_20261102_1351_cua-programmatic-toolkit-55c8ca578be5", "C_20261102_1705_cua-programmatic-toolkit-df5a720a6ff3", "C_20261103_0300_cua-programmatic-toolkit-e7b22d2997cc", "C_20261103_0542_cua-programmatic-toolkit-30394ccdd241"]
sources: ["cua-dataset:reports/2026-11-05-repair-commits/catalogue.json#R19"]
---

# 滚动、元素点击的service端点

2026-11-05 的逐提交修复与改动分类。

模块 · macOS pointer接收者

机制与范围 · 滚轮、露出后的元素点击和截图点统一保留原view-service端点；presenter命中不覆盖真实service，派发仍受原窗口及点位证明约束。

当时的验证 · Shotcut完整露出/选文件链及OpenSCAD当前Open坐标已验；旧超时原因独立。

涉及问题 · MACOS-SCROLL-SERVICE-01、MACOS-CLICK-SERVICE-01、OPENSCAD-POINT-01

涉及提交 · 18ba4e31、0b8a34de、df5a720a、d97662f6、cac5900a

来源 `cua-dataset:reports/2026-11-05-repair-commits/catalogue.json#R19`。

[相关 · 前身 · Route native service scrolls to their retained vi…](C_20261102_1312_cua-programmatic-toolkit-cc071ad9d447.md) · [相关 · 前身 · Qualify keyboard insertion when text views omit A…](C_20261102_1351_cua-programmatic-toolkit-55c8ca578be5.md) · [相关 · 前身 · Retain original service pointer targets behind pr…](C_20261102_1705_cua-programmatic-toolkit-df5a720a6ff3.md) · [同月目录](INDEX.md)
