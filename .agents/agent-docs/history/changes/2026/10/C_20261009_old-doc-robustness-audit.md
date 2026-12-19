---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/robustness-audit.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 无障碍质量不稳定时的鲁棒性审查

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

已有多项通用修复，但尚未形成完整的降级链。 良好无障碍接口上的常用操作经过独立原生夹具和真实任务检查；不完整接口的兼容仍是部分覆盖。stage21 已补齐主进程与确证包内辅助进程的可见窗口发现；stage22 增加这些窗口的视觉总览和独立原图，但视觉键盘仍依赖部分AX信息，无法承诺“AX 不好时总能改看截图继续”。跨平台目前也只有统一接口与macOS实现，Windows/Linux不能按同等完成度表述。

良好AX：理解结构并高效执行 · 保留区域层级、原生标签关联、窗口/模态关系、焦点与选区区别；自动full/diff、正文Value分页；原生元素输入、跨窗口路由。独立观察、输入和窗口夹具，以及部分selected任务已通过 · 成功率和成本不能由单个夹具推广到所有应用；任务5–8已出现仍未解决的编辑模式与原生能力差异

## 机制与选择

以能力和结构选择动作。 AXPress、下拉原生展开、原生选择、编辑器解析、焦点确认等依据系统数据，不判断软件名称。嵌入服务的键盘路由根据原生呈现进程与实际进程关系。覆盖范围仍受桥接实现影响。

按已观察窗口保存上下文。 相同标题窗口有不同引用，窗口/控件换身份时旧操作被拒绝；文本正常变化不使身份过期。文档菜单优先保留原对象和父链，只有本次确认切换主文档时，才允许按前后唯一的原路径重取命令；同名路径须重新观察。它减少了错误目标，但仅阅读另一个窗口并不能让应用的全局菜单自动变成该窗口的菜单。

## 验证及边界

stage21 的第一轮 ReAct 夹具只在内部记录 Commit 回调，没有任何界面变化。模型正确完成窗口发现和点击，但又用坐标、Space 重复触发同一按钮，试图得到反馈。这不能靠后端把 dispatched 改成 verified 来解决：没有可观察结果就应保留不确定性，界面不变也不是动作失败的证据。

随后夹具增加可见的 Committed 状态，用于验证“观察 → 执行 → 再观察确认”的完整闭环。两轮轨迹分别保留，不把原始无反馈场景描述为模型已验证成功，也不把减少的调用数当作后端算法的纯性能提升。Skill 补充的是这条通用解释边界，而非某个软件的重试步骤。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/robustness-audit.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `6ca4e944f4c24d46`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/robustness-audit.zh-CN.md)

[同月目录](INDEX.md)
