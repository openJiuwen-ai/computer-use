---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/linux-numeric-focus-20261019.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# [Linux] Linux 数值输入与焦点搜索：根因修复和原任务复验

研发或验收记录。日期 2026-10-19 采用来源标明的日期。

可编辑增减器没有 Text 接口。 原任务第 50 步要将 Top 替换为 84，工具却因找不到文本编辑器拒绝。通用 QQuickWidget／SpinBox 复现显示：原生对象自身带 EDITABLE、FOCUSABLE、Component 和 Value，children 为 0，确实没有 Text／EditableText。这不是压缩丢掉内部节点，也不是该控件不能键入。旧版公开 Element 替换同样失败；对同一原生控件按键可以输入 84。

修复将这类明确声明编辑能力的增减器纳入现有键盘全文替换路线。后续真实任务证明，只有原生 focus 返回成功不足以建立内部编辑焦点；因此最终配方在授权允许时，对同一原生对象点入、全选、键入，一次执行到底，点击即可能产生效果，不在失败后换路线重放。有 Text 的控件继续严格核对完整选区；无 Text 时如实保留 selection unknown。没有可确认 editor／caret 的数字框不开放普通 Element 插入，不通过点击改变插入位置。窗口、模态、接收者和连续输入检查不删除，不自动补 Return。

## 机制与选择

日期：2026-10-19。范围：OSWorld 2.0 的原始任务 044、独立 Linux ARM64 UTM 克隆、Qt Quick／Qt Widgets 通用控件。主协调者负责部署、原始任务重跑和轨迹审阅；独立 A 负责原生复现及公开 MCP 复验，B 负责官方／开源查证、生产修复和机制回归。

后续候选冻结六个生产文件：公共编辑能力推导，以及 Linux 的 NativeKeyboard、NativeTypedText、NativeSequenceReceiver、NativeElementPointer、NativeText。全部 Python 检查为 1765 项、84 项按环境跳过、86.585 秒、OK；文档／Skill 315 个文件的链接与签名检查、协议／架构边界和 git diff --check 通过。Linux 专项 684 项、57 项跳过，公共执行／语义 167 项通过。

## 验证及边界

Task03 的 ReAct Agent 使用已配置的 deepseek-flash，2026-10-19 22:09:42 至 22:26:42 执行，正常退出 0；123 个模型步骤、122 次工具调用，其中 Computer Use 120 次，另外两次为待办更新。未修改的官方评分为 1.0／1.0，基线 Task01 为 0.6。任务耗时约 17 分钟，不能把这次分数提升解释成端到端速度提升。

原来无法输入的无 Text 数字控件 · 第 85 步 element("1991").typeText("84", {"replace": True}) 派发，随后元素读回 84.0；第 86 步完整桌面图确认实际参数为 84。没有模型反复按加号代替

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/linux-numeric-focus-20261019.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `16232a8b6910c8aa`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/archive/acceptance/2026-10/control/linux-numeric-focus-20261019.zh-CN.md)

[同月目录](INDEX.md)
