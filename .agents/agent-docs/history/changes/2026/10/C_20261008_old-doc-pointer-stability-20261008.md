---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/pointer-stability-20261008.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 虚拟鼠标位置稳定性修复（2026-10-08）

研发或验收记录。日期 2026-10-08 采用来源文件或批次日期。

本次只修改虚拟鼠标的目标生命周期与显示几何，没有调整输入派发、焦点、窗口选择或模型接口。

新命令 begin() 会用最后已画出的位置覆盖当前目标，并使上一条异步几何结果失效。快速动作后接空操作时，尚未绘制的新目标被丢弃，鼠标回到旧控件。

## 验证及边界

npm run test:pointer-stability 直接链接生产 AgentPointer、几何及动画组件，在一次性 AppKit 窗口中读取实际浮层可见性、窗口和 Core Animation presentation 层位置。包括真正的 AX 按钮；不发送键鼠输入、不写 AX。运行期间用 caffeinate 保持唤醒。

旧实现：14 项中 9 项失败。例如快速动作后预期 (410,210)，实际回到 (90,90)；边缘预期 (554,326)，实际变成 (528,296)；内部目标通知使第一控件的位置变为第二控件的位置。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/pointer-stability-20261008.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `a257724b514865bb`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-10/agent/pointer-stability-20261008.zh-CN.md)

[同月目录](INDEX.md)
