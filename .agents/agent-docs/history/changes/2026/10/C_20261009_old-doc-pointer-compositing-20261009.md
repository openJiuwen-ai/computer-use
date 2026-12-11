---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/pointer-compositing-20261009.zh-CN.md", "document-revision:8ed8fbe59c4807881f09ca508f9935c41d959211"]
---

# 透明覆盖层、窗口切换与虚拟鼠标（2026-10-09）

研发或验收记录。日期 2026-10-09 采用来源文件或批次日期。

本次仅修改虚拟鼠标的显示层级和遮挡实现，不修改应用激活、输入路由、窗口授权、模型接口或截图隔离。

用户反馈：执行 Agent 时基本看不到实际目标窗口中的鼠标。最近的 ReAct 会话为 2026-10-09T09-08-39-911Z-MQlNrw，对应 MCP 日志为 2026-10-09T09-09-04-669Z-ada5bc9c-6b41-4ee1-ba8e-6b57eaf72373.jsonl。它使用 shared、允许前台辅助，后端在上次修复构建后启动。

## 机制与选择

删除按窗口矩形推测遮挡的逻辑。透明且不接收输入的指针面板与目标采用相同窗口层级，通过 order(.above, relativeTo: targetWindowID) 紧贴目标之上。窗口前后变化时更新这个关系，由 WindowServer 负责真实像素的透明度、遮挡和裁剪。

透明的录屏／共享覆盖层不会把鼠标抹掉，不需要按应用名称排除窗口。

## 验证及边界

原生显示回归 30 项通过。测试改用普通层级窗口，增加实际合成像素检查：透明覆盖层下有 302 个指针蓝色像素；不透明覆盖时为 0；目标窗口置前恢复到 302，置后归零，解除遮挡恢复到 302。弹窗、历史位置、待机和 reset 等原有回归仍通过。该轮前台和真实鼠标首尾采样均保持不变。

实际 MCP 链路通过。独立测试 App 的普通窗口上叠加透明面板，经 computer_use 选择明确工作窗口、读取并在元素中输入 visible pointer。读取后 9 帧和输入后 9 帧均检测到指针；实际文本值正确，前台和真实鼠标首尾位置不变，computer_use_reset 后指针像素归零。此检查使用真正的独立后端进程，并不将显示组件直接嵌入业务 App。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/agent/pointer-compositing-20261009.zh-CN.md`。 版本 `8ed8fbe59c4807881f09ca508f9935c41d959211`。 内容摘要 `c9fafa9501b1664d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/8ed8fbe59c4807881f09ca508f9935c41d959211/docs/archive/acceptance/2026-10/agent/pointer-compositing-20261009.zh-CN.md)

[同月目录](INDEX.md)
