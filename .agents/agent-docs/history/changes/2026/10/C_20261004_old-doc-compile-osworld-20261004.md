---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/compile-osworld-20261004.zh-CN.md", "document-revision:6d493fa0b2244d0b0a2b476b76baf063ff4eec74"]
---

# Compile 优化与 OSWorld 验收记录（2026-10-04—05）

研发或验收记录。日期 2026-10-04 采用来源文件或批次日期。

format-generate · 51 次工具调用、6 次错误；来源产物通过，模型在任务阶段研究编译模块，人工中断，未产包

format-generate-2 · 27 次任务调用、1 次错误；整列设置连带改变 C1 格式，产物校验拒绝；Compile 16 次调用未产包

## 机制与选择

隔离任务与 Compile。 宿主在任务最终答复后启动独立模型上下文和 JS 作用域，保留主对话变量；Compile 不继承原任务试错、不使用 Decision 工具，下一轮任务重建观察基线。原任务不限步骤，Compile 预算为 64 次模型请求。

按需提供来源证据。 source() 返回代码索引、动作/观察计数及已有草稿的历史失败；按 executionIds 取实际观察。原生树提供规范角色和保留中间容器的候选层级路径，避免从渲染词猜角色、遗漏非透明容器或用重复区域作为首锚点。候选路径仍需要重新定位和验证。

## 验证及边界

npm test：394 项通过（桌面 Agent 结束后串行执行，避免桌面租约争用）。

npm run test:agent：125 项通过。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/compile-osworld-20261004.zh-CN.md`。 版本 `6d493fa0b2244d0b0a2b476b76baf063ff4eec74`。 内容摘要 `0e732dcae8d727d3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/6d493fa0b2244d0b0a2b476b76baf063ff4eec74/docs/archive/acceptance/2026-10/agent/compile-osworld-20261004.zh-CN.md)

[同月目录](INDEX.md)
