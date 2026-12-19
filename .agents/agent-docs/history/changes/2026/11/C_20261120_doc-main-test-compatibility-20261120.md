---
topics: ["verification"]
relations:
  related: ["I_20261120_cua-0066-isolated-utf16-breaks-observation", "I_20261120_cua-0067-offwindow-action-description-loss", "I_20261120_cua-0068-rust-timing-clobbered-by-mcp", "I_20261120_cua-0069-rust-render-diff-midrun-cancellation"]
sources: ["cua-docs:main-test-compatibility-20261120.zh-CN.md"]
---

# 公共 main 的测试适配与回归审查

研发或验收记录。日期 2026-11-20 采用来源文件或批次日期。

公共 main 固定为 c0e29a0f，参考套件固定为 efficiency-rust 的 90ffb4bf。适配工作位于独立分支 codex/main-test-compatibility，涉及 Python 测试、测试用的协议回放和 Rust 的 #[cfg(test)] 测试。公共 API、驱动、选路和生产渲染代码沿用 main。

在参考源码上收集到 3,189 个原用例。首次交叉运行使用公共 main 的 SDK，但加载参考分支的测试。1,945 个用例进入运行，其中 1,798 通过、120 失败、24 个初始化报错、3 个跳过。106 个测试文件在导入阶段报错。按参考版本逐个 pytest ID 回查，1,244 个未收集用例全部出自这 106 个文件。逐项清单覆盖这 1,244 项以及另 147 项初次未通过用例。 逐项清单

## 机制与选择

对 Rust 持有的 512 节点测试树设置原调用的停止信号。准备阶段仍能在原生批次中主动检查。终端渲染只在完成时检查一次，比较索引只在整个原生调用前后检查。宿主最终仍能阻止超时批次被缓存或交付，但不能在这两个原生阶段及时响应取消。旧用例在工作中途触发预算或取消时，要求所在阶段停止后保留原本已经取得的采集。

预算适配用例保留 4 个严格预期失败，覆盖渲染和比较的取消、超时，另保留超时结果未提交的通过对照。2,000 个合成按钮的几何布局另有扩展性问题，两版在同一 5 秒对照上都未完成。该压力结果尚不能归为本次迁移引入的性能回归。

## 验证及边界

PR 新增的 22 项 Rust 测试和改动的 1 项 UTF-16 测试迁到 tests/native/accessibility/。原测试模块只保留测试构建引用，184 项 Rust 用例的名称和结果一致。单独复制发布所需的 crate 源码亦通过 release 编译检查。

复核保留四类已复现的修复。窗口外字段提示的全树渲染限于 macOS，比较证据延续原平台范围。使用真实格式的 UIA 数据验证字段移出窗口的 Windows 差分，迁移前回归版本失败，收窄后通过。恢复原有 pytest 配置，空参数和显式 tests/ 均收集 293 项 UT，tests/regression 可显式运行。

原件 `cua-docs:main-test-compatibility-20261120.zh-CN.md`。 内容摘要 `cae4ce6ac5fa239e`。

[相关 · 孤立 UTF-16 单元可使整份无障碍观察失败](../../../issues/2026/11/I_20261120_cua-0066-isolated-utf16-breaks-observation.md) · [相关 · Rust 展示漏掉边框外可操作字段说明](../../../issues/2026/11/I_20261120_cua-0067-offwindow-action-description-loss.md) · [相关 · MCP 接收时间覆盖 Rust 原始阶段时间](../../../issues/2026/11/I_20261120_cua-0068-rust-timing-clobbered-by-mcp.md) · [同月目录](INDEX.md)
