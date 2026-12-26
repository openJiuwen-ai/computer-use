---
topics: ["target-binding", "input-routing", "window-observation"]
relations:
  related: ["C_20261207_dataset-batch-2026-12-07-random-100", "I_20261208_0556_cua-0440-d15-056-qgis-layer-element-right-click"]
sources: ["cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D15-056-qgis-layer-element-right-click"]
---

# [macOS] D15-056-qgis-layer-element-right-click · Qt 树控件查询同一行时会重新构造 AX 引用。旧版把不同引用直接判成其他控件，导致两条 QGIS 图层链的右键误拒。

任务 `D15-056`。条目按原批次日登记；来源中的处置可包含后续复验。

原台账状态 · recovery_verified

原台账责任判断 · macOS AX reference identity across tree enumeration and point hit testing

范围 · Qt 树控件查询同一行时会重新构造 AX 引用。旧版把不同引用直接判成其他控件，导致两条 QGIS 图层链的右键误拒。候选版在定向点击的命中验证中复查原引用、共同父容器和唯一行位置，同一图层一次右键打开正确菜单，真实后台的相邻 BOM 行也打开自己的菜单。原图层被同名图层原位替换后，旧引用仍返回 stale_target 且零派发。

来源 `cua-dataset:runs/2026-12-07-macos-random-100/issues.json#D15-056-qgis-layer-element-right-click`。

[相关 · macOS 随机百题验收](../../../changes/2026/12/C_20261207_dataset-batch-2026-12-07-random-100.md) · [相关 · \[macOS\] QGIS 同一 Qt 树行的 AX 代理变化导致右键误拒](I_20261208_0556_cua-0440-d15-056-qgis-layer-element-right-click.md) · [同月目录](INDEX.md)
