---
topics: ["verification"]
relations:
  related: ["I_20261121_cua-0235-webkit-rich-full-range", "I_20261121_cua-0236-webkit-signed-title-coordinate", "I_20261121_cua-0298-dsh-benchmark-realism", "I_20261124_cua-0307-canvas-directed-resize", "I_20261124_cua-0308-drag-element-contract", "I_20261124_cua-0309-calc-popup-preparation", "I_20261124_cua-0310-vscode-directed-search-input", "I_20261124_cua-0311-vscode-workspace-tree-scope", "I_20261124_cua-0312-keypress-spelling", "I_20261124_cua-0313-keynote-default-wps", "I_20261124_cua-0314-keynote-open-scope", "I_20261124_cua-0315-maps-shot-provenance", "I_20261124_cua-0316-maps-outside-ui", "I_20261124_cua-0317-maps-stop-after-output", "I_20261124_cua-0318-maps-benchmark-contract", "I_20261124_cua-0321-display-application-reopen", "I_20261125_cua-0305-calc-fill-plan", "I_20261125_cua-0306-calc-timeout-ref", "I_20261125_cua-0319-deepseek-interruption", "I_20261125_cua-0320-calculator-session-values"]
sources: ["cua-docs:e2e_tasks/local-vs-main-regressions-20261126.zh-CN.md"]
---

# 本地开发版相对公共 main 的端到端退化分析

研发或验收记录。日期 2026-11-26 采用来源文件或批次日期。

对比本地开发构建（基于 102afe77，带工作区修改）与公共 main（c0e29a0f）。两批均以 DSH 0.2.2-rc.3 调用 deepseek-flash，推理强度为 high。兼容性组每项各一次，真实应用组每项各五次，对齐原记录中最终计分的时限。通过按独立核验的产物或状态统计，正常结束和超时独立统计。两批的构建和桌面状态有差异，且早期部分超时试次按原规则复跑后才计分。 本地兼容性配置 · main 兼容性配置 · 真实应用实验口径

可直接定位的操作偏差是 WebKit 的键盘准备坐标合同和整段替换效果，以及遮挡 Canvas 的缩放手柄命中与派发效果。

## 验证及边界

WebKit先固定负坐标、键盘准备和整段替换。两个偏差都可在原任务前半段用单一调用观察，且有原始回执与作用对象。

Canvas先测右下角的一次定向拖拽，记录真实手柄命中、页面事件和落盘尺寸。用同一遮挡条件判断是否存在必须置前的 P4 依赖。

原件涉及 范围与结论、兼容性 04 WebKit 输入、兼容性 06 Calc 表格填充、真实应用 09 遮挡状态下缩放 Canvas 卡片、真实应用 04 Calc 订单汇总、真实应用 07 VS Code 批量更新文档。

原件 `cua-docs:e2e_tasks/local-vs-main-regressions-20261126.zh-CN.md`。 内容摘要 `2c4bc77705952e94`。

[相关 · \[macOS\] WebKit 富文本全文替换需要实际完整选区](../../../issues/2026/11/I_20261121_cua-0235-webkit-rich-full-range.md) · [相关 · \[macOS\] WebKit 左侧副屏负坐标使冷窗标题准备失效](../../../issues/2026/11/I_20261121_cua-0236-webkit-signed-title-coordinate.md) · [相关 · \[macOS\] 公共 main Canvas 通过率缺持续遮挡与普通首次手势共同分母](../../../issues/2026/11/I_20261121_cua-0298-dsh-benchmark-realism.md) · [同月目录](INDEX.md)
