---
topics: ["agent-integration", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/decisions-execute-20261016.zh-CN.md", "document-revision:6512e8f17393f204de7b0ceb54e548aa855827d1"]
---

# App.execute 第一阶段验收（2026-10-16）

设计或调查。日期 2026-10-16 采用来源文件或批次日期。

实现固定工作窗口内的明确目标执行。Agent 调一次 App.execute()；内部统一使用 Decisions 选择候选，复用现有 App / Element 和协议 5，动作后显式观察。原生 Swift、Linux、Windows 控制实现未改动，没有应用名称特判。

实机为 macOS，模型为已有配置中的 deepseek-flash，通过 Chat 本地适配器请求，thinking.type=disabled，不输出推理或 JSON 动作。使用 shared 模式、COMPUTER_USE_FOREGROUND_ASSIST=0；本记录不声称启动测试应用时从未激活前台，也不作为桌面隔离验收。

## 机制与选择

候选值与选项编号冲突。 初版执行器用了从 0 起的候选值，而 Chat 模板输出从 1 起的选项编号。虽然解析映射符合协议，模型仍可能把候选值当成输出编号，选择相邻动作。第一次小场景中，无按钮保存错误选择了相邻的空格操作；导出错误选保存，甚至把不符合文件名的结果判断为完成。执行器已把候选值与选项编号统一为从 1 起；共同 Decisions 接口仍支持任意候选值。修复后重新执行三个场景，独立文件核对全部通过。回归测试固定检查编号一致，不能仅测解析器返回合法值。

空格键拼写不符合 SDK。 初版生成 Space，公开键名是 space。已修正，并测试三平台所有生成快捷键均通过公开键名校验。

## 验证及边界

机制测试覆盖：有/无按钮、多步弹窗输入、菜单读取、缺少输入、拒绝、解析失败、原生未派发失败后改选其他路线、未知效果只观察不重放、无变化不重复输入、工作根变化、多窗口需选择、并发 SDK 操作使待执行选择失效、总期限、模型超时、取消、600 个候选分组、可选图片，以及 MCP 只交付摘要/最终树但完整记日志。

模型层既有契约测试加执行层与传输测试，覆盖同一个 App.execute() 通过模拟 HTTP 分别使用原生 Decisions 与 Chat；两条路径均经过生产 SDK、协议 5 和状态化驱动夹具，验证文字实际进入驱动状态。原生模型客户端生命周期、MCP 可选配置和关闭也已覆盖。文档链接、SDK/Skill 签名、三平台生成文件、架构边界、macOS 构建和 wheel 打包检查通过。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/decisions-execute-20261016.zh-CN.md`。 版本 `6512e8f17393f204de7b0ceb54e548aa855827d1`。 内容摘要 `c8c3b789a6120898`。

[同月目录](INDEX.md)
