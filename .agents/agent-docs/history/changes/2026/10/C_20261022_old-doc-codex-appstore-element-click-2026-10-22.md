---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/codex-appstore-element-click-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# Codex 点击 App Store Updates 的实际路径核查

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

日期：2026-10-22。对象：19:38:46 的 storeApp.click(12)，即 Codex Computer Use 成功从 Discover 切到 Updates 的那一次调用。结论是：请求以元素编号进入原生服务，并实际执行了 App Store 的合成焦点准备；现存日志无法唯一确定最后执行的是 AX 动作还是窗口定向鼠标。不能据此称成功路线为全局 HID。

本项目此前失败的一次点击使用内部 AXButton 的 AXPress，没有焦点准备。两次操作的对象层级与准备流程不同，尚不能把成功归因于其中单一差异。

## 验证及边界

本次路径核查完成了 API、IPC 形状、原生元素入口、静态选路、实际准备和界面结果的关联。最后的派发 API 仍未唯一识别：缺少 AXUIElementPerformAction 的动作参数，或 CGEvent post 的事件参数与调用栈。目标行的实际动作集合、内部强制鼠标开关和焦点 helper 的具体分支也没有当时的快照。

要补齐末端，应在一次新的明确测试中同步捕获 AX perform 与 CGEvent post 两类调用及调用栈，并关联同一请求、目标对象和准备／正式派发阶段。新的测试只能证明新一次执行，不能追认本次未保存的状态。现有证据不支持“Codex 一定用了 AXPress”“一定写 AXSelected”或“只有全局鼠标才能成功”这些结论。

原件涉及 1. 制品与证据范围、2. 从 API 到原生元素点击、3. 本次实际观察到的步骤、4. 最终派发的两个候选分支、5. 与项目失败调用的对比、6. 尚未恢复的末端证据。

原件 `cua-programmatic-toolkit:docs/research/control/codex-appstore-element-click-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `92587db525adda1d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/codex-appstore-element-click-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
