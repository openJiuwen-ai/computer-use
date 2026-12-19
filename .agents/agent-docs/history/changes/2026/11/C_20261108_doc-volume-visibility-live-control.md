---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-055/attempt-001/control/volume-visibility-live-control.zh-CN.md"]
---

# D16-055 体渲染可见性开关复验

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

原运行中，SDK 把 Slicer 的 Volume: 暴露为 AXCheckBox，其 AX 矩形为屏幕点 (6, 177, 78, 21)。元素点击的原生预检用 CFEqual 验证了中心点命中的确是原来的 AX 节点。随后按下和释放均投向同一窗口和进程。中心 (45, 187.5) 位于文字区域，紧接的显式读取仍是未选中。后续在同一个矩形内改点左侧眼睛 (14, 188)，沿同一条定向路线立即显示体渲染。这里定位到的是 AX 命中范围比实际可点击区域大。日志未采集 Slicer 的内部输入处理器，尚无法解释应用为何只在眼睛处响应。 原生路由与行号

原生确实枚举了 AXPress（Toggles the state）和 AXRaise（Sets the focus）。AXPress 在自动点击的复选框／单选框路线中因缺少完整激活证据被排除，AXRaise 也因不满足点击语义而未被选中。四份原始 AX 属性目录没有公布 AXActivationPoint，当时对该属性单独调用的状态和返回值没有入档。已有机制会读取该属性，将有效、不同于中心且在范围内的提示点放在中心前，再核验 AX 命中。没有提示点时，中心命中原节点即可选中该候选。 选路证明 · 复选框语义策略 · 提示点读取 · 候选点顺序

## 验证及边界

每组使用同一已封存版本和同一隔离的 Slicer 输入。在专用 Slicer 实例打开原任务场景并选择 volume 和 Volume Rendering。绑定本组独有的 PID、CGWindowID 和窗口范围。用窗口级截图和独立的显式 AX 读取，确认开关关着且三维视口没有渲染实体。每组只做一次有可能改变状态的调用。验证完关闭专用实例，重新从只读原输入建立下一组。若本组的窗口、场景或初态不同，停止这组并保留日志。无需全局鼠标键盘。

在任何写入前直读原生属性。 使用拥有正常 Accessibility 授权的隔离观察器，按该组 PID 取应用 AX 对象，再按真实窗口绑定、控件角色、标题和窗口内路径定位同一控件。记录 AXUIElementCopyAttributeNames 和对该控件单独调用 AXUIElementCopyAttributeValue(..., "AXActivationPoint", ...) 的原生状态、类型和精确点；同时保留位置、大小、动作列表和窗口身份。

原件涉及 后续受控实机验证。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-055/attempt-001/control/volume-visibility-live-control.zh-CN.md`。 内容摘要 `97d72bd075a91122`。

[同月目录](INDEX.md)
