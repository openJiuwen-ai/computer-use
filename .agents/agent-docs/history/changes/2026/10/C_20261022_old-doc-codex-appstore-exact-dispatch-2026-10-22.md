---
topics: ["action-receipts", "input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/codex-appstore-exact-dispatch-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# Codex 点击 App Store：目标鼠标事件的实测补证

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

日期：2026-10-22。本轮新样本已确认：Codex 对 Updates 展示行执行一次 click(12) 后，向 App Store 的目标窗口发送了一对位于 Updates 行上的鼠标 down/up，页面成功从 Discover 切到 Updates。 结合相同制品已核验的原生实现，对应窗口定向的 sendClick → CGEventAPI.postToPid 路线；末端 API 的归属是静态代码与运行事件的组合证据，没有取得调用栈或运行时软链接地址。

这补齐了“新一次成功点击确实发了目标鼠标事件”，不把该结论追认到 19:38:46 的历史点击。旧样本为后台准备情境，本次目标已在前台。

## 验证及边界

项目 · 19:38:46 历史成功调用 · 20:12:05 本次成功调用

操作 · storeApp.click(12) · exactStore.click(12)

原件涉及 1. 制品、操作与证据、2. 新样本的实际鼠标证据、3. 与静态派发路线的连接、4. Transformed 行的动作语义补充、5. 焦点准备与两个样本的边界、6. 限制与清理。

原件 `cua-programmatic-toolkit:docs/research/control/codex-appstore-exact-dispatch-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `1759f3d17813a3a1`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/codex-appstore-exact-dispatch-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
