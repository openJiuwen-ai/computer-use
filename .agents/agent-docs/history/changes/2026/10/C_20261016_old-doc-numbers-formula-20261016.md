---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/numbers-formula-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# Numbers 公式与 Excel 导出：完整 Agent 复跑

研发或验收记录。日期 2026-10-16 采用来源文件或批次日期。

冻结源码 400ddfc6cf91768a2e45b0445f7691a475427de1，驱动 SHA-256 500cca5a57c40c8a2231c50f3e1fe64fb3cf5652507752b266b2a73b350b94c2；macOS 26.6.1／Apple Silicon，Numbers 15.1，已配置 deepseek-flash，正式 Skill／MCP。shared、前台辅助已授权，经验／Decision／演示置前关闭，期限仍为 600 秒。

独立 CSV 有 A1:E5 数据；任务要求为 D2:D4 输入数量×单价公式、D5 求和，保护其他内容及源 CSV，并导出坐标布局相同、无额外标题行的 Excel。没有在执行中给模型提示、修改评分或延长期限。

## 机制与选择

首次选择 · 对 D2 的原生动作与一次坐标点击均返回 dispatched；后续图没有显示选中单元格。App 输入也没有可见公式 · 回执未承诺效果。原生原因未证明，不将“无可见变化”当作可安全自动重放的依据

坐标恢复 · 后续双击选中了 C2，截图与树都可辨认；模型 Escape 后改用 D2 元素 · 属于模型定位错误／恢复；没有先向 C2 写入业务文字

## 验证及边界

Apple 说明，普通不活跃窗口的首次 mouse-down 可能只使窗口成为 key，未传给底层 View；控件是否接收由 acceptsFirstMouse 决定。项目现有 原生指针验收已单独验证这种正常行为，不会自动追加内容点击。参见 Apple 鼠标事件说明和 acceptsFirstMouse)。

这仅说明“首次点击后界面未选中”存在合理的系统机制，尚未证明本轮 Numbers 的原生 AXPress 或坐标点击确属该机制。不能为通过任务，按应用名称添加点击重放、删除身份保护或将输入静默改成粘贴。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/numbers-formula-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `92d516e7814f7760`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/control/numbers-formula-20261016.zh-CN.md)

[同月目录](INDEX.md)
