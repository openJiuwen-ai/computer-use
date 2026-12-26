---
topics: ["input-routing", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/window-input-acceptance.zh-CN.md", "document-revision:598450ff28338da5705767e6a40520dc23ee5136"]
---

# 多窗口输入与跨应用观察验收

研发或验收记录。日期 2026-09-22 采用Git 提交日期。

本轮针对 2026-09-18 ReAct 会话中两类工具限制修复：选中的非当前窗口可以读取但不能输入；读取另一个应用后，原应用的输入引用失效。保持 Computer → App → Element，没有增加公共方法、参数或通信消息。

app.read({ window }) 仍然只观察，不激活窗口。后续操作由后端准备本次观察选择的窗口，再核验输入窗口与目标控件；不会要求模型自行处理 AXMain、内部编辑器或窗口响应链。

## 验证及边界

npm test · 80 项通过，包含跨 App 引用、输入路由、diff、失败隔离及日志归属

npm run test:macos · 37 项树渲染、16 项窗口选择及应用发现、引用身份检查通过

原件涉及 实现变化、选中的窗口可以接收后续操作、各应用分别保存观察、验收证据、限制与未覆盖项。

原件 `cua-programmatic-toolkit:docs/window-input-acceptance.zh-CN.md`。 版本 `598450ff28338da5705767e6a40520dc23ee5136`。 内容摘要 `24b6dfb887a25fa0`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/598450ff28338da5705767e6a40520dc23ee5136/docs/window-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)
