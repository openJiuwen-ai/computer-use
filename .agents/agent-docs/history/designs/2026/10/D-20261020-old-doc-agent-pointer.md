---
topics: ["input-routing", "agent-integration"]
sources: ["cua-programmatic-toolkit:docs/design/agent-pointer.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# Agent 虚拟鼠标

设计或调查。日期 2026-10-20 采用Git 提交日期。

2026-10-08：macOS 已实现。这是独立的可视化功能，不参与控制决策。 用一只雾蓝色指针告诉用户 Agent 正在操作哪个位置；元素点击、输入、聚焦使用同一种表示。使用 App 期间持续显示，操作结束后空闲 5 秒淡至 40% 不透明度。既有模型 API 和后端协议没有新增参数。

2026-10-13：恢复 v5 原生执行管线的显示通知。此前绘制组件和默认开启的开关仍在，但执行入口没有创建、更新它，导致实际操作时不显示。此次沿用原有外观、动画与截图隔离，只重新连接观察、操作和清理生命周期。

## 机制与选择

采用用户选定的 A「冷瓷白」最终版本，沿用无柄、圆润、下侧内凹的指针轮廓。上图右侧为当前正式样式。原生实现使用 Core Graphics 矢量路径和 Core Animation 图层；静态绘制来自统一 SVG，动画参数来自 motion.json。

显示层接收既有操作目标和阶段，只负责绘制。动画不阻塞输入，不建立焦点、不激活应用、不发送真实鼠标事件、不增加等待或重试；几何读取和绘制失败不改变操作结果。快速操作时追随最新状态，省略过期动画，不为展示而重放操作。原有截图、系统共享标记、桌面模式和模型 API 均不因换肤而改变。

## 验证及边界

NativeDesktopState 持有当前驱动连接的显示实例。NativeExecution 在写操作 begin 时建立 Activity，跨 inspect、准备及 execute 保持；NativeOperation 在正常结束、取消或超时后的实际收尾完成时通知它结束。单个 RPC 返回不代表整次输入已经结束。

NativeExecution 在已绑定的执行步骤中传递原始目标元素；未指定元素时可使用已确认的输入接收者。句柄只从原有 registry 取得，显示几何由独立队列解析。NativePointerUnit、NativeDesktopUnit 在派发处传递原有事件坐标，不增加或改变输入事件。

原件 `cua-programmatic-toolkit:docs/design/agent-pointer.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `e70e7dc137151765`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/design/agent-pointer.md)

[同月目录](INDEX.md)
