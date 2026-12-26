---
topics: ["agent-integration"]
sources: ["cua-docs:decisions/decisions.md"]
---

# Computer Use 的 Decisions 阶段委托设计

设计或调查。日期 2026-11-24 采用来源标明的日期。

2026-11-24 版。主 Agent 接口与首轮 Harness 原型已打通，推广取决于真实任务的质量与耗时对照。

内置 HTTP 后端现在同轮选择操作和可选对象，按需补问参数或完成证据。Decisions Harness 多题调用提案

## 机制与选择

主 Agent 的调用面保持一个 app.delegate。宿主用 Computer(decisions=...) 注入实现了异步 choose(question) 的后端，或配置 HTTP 适配器。后端收取当前题的 node、question、context、只读 choices，在启用视觉时可取得该轮截图。单题回答为一个选项 ID。提供 choose_step(operation, target) 的后端还可一次返回两个题的答案；仅提供 choose 的自定义后端继续使用逐题流程。主 Agent 只在阶段结束、需要接手或出错时收到控制权。

已观察 · 指令、输入、当前窗口、可选对象及来源 · 选择操作和可选对象，或选更新观察、完成、交回

## 验证及边界

打通同一条调用链。 先做一段同步 delegate，接通目标、操作、值引用、已有 SDK 执行和阶段结果。以地图查询验证语义选项与明确无结果，以订单表单验证跨步骤读写。通过同一 SDK 在 Python、MCP、DeepAgent 运行，核对调用者实际获得的字段、截图、回执和中断进度。

用回放定位错误。 覆盖同名候选与倒序、正确项在后续页、界面已达成、原值带前导零、补读导致换页、写入可能已派发、后端返回无效选项。分别记录目标未进入候选、选错目标、选错操作或值、派发失败、误判完成。已有的地图文本回放可用作输入，局部样本的时延不代表整段提速。已有回放

原件 `cua-docs:decisions/decisions.md`。 内容摘要 `1914df74ef997913`。

[同月目录](INDEX.md)
