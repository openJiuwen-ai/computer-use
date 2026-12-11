---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/control/tencent-meeting-diagnosis-2026-10-21.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 腾讯会议预定操作：三类问题定位

研发或验收记录。日期 2026-10-21 采用来源标明的日期。

日期：2026-10-21。应用：腾讯会议 3.45.10（132210980），macOS，shared 模式。范围为首页观察、预定页及时间下拉框；本轮没有再次提交会议，也没有修改产品代码。原先已经创建的明日会议保持不变。

P2 · 弹出内容的逻辑包含与真实窗口未贯通 · 原生窗口/对象事实、公共范围组织 · 模型不必自行拼接弹窗与宿主；仍守住文档范围。此例已有视觉路线，不单独作为 GA 阻断项

## 验证及边界

应优化的是后台鼠标路线选择及准备机制。 优先保留原生语义动作；后台指针路线需要独立的适用证据、窗口定向派发和最终边界检查。不能只凭后台身份就排除整类按钮操作，也不能仅把全局拒绝条件删掉。

不应放宽“全局鼠标必须发给实际目标窗口”的检查。 复现时实际前台仍是 Codex，直接允许后续 HID 派发可能影响其他应用。失败的前台激活不能当成成功，也不能在不确定已经派发时换路重放。

原件涉及 证据与边界、1. 首页主要按钮不在树中、2. 预定页、日期和时间弹窗被列为独立实例、3. 时间选项能读到，点击或按键失败、3.1 原来的 10:00 元素点击：几何路线不可用、3.2 原来的 Home 按键：焦点仍在主题输入框。

原件 `cua-programmatic-toolkit:docs/research/control/tencent-meeting-diagnosis-2026-10-21.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `37a8e4d1ce0f21e5`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/tencent-meeting-diagnosis-2026-10-21.zh-CN.md)

[同月目录](INDEX.md)
