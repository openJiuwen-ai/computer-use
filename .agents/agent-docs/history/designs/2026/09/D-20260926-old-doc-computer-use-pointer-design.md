---
topics: ["input-routing", "architecture"]
sources: ["cua-programmatic-toolkit:docs/computer-use-pointer-design.zh-CN.md", "document-revision:0af43d32ff215562eaf1626cd483e70bc0df7df0"]
---

# Computer Use：鼠标输入

设计或调查。日期 2026-09-26 采用Git 提交日期。

状态：真实坐标点击和滚动已实现；最小拖动已接入 SDK 和 macOS 后端，尚未通过实机验收。保留 Computer → App → Element，一个 MCP 工具。当前完整 API 以 Skill 和接口文档为准。早期提案曾把所有鼠标输入限制为 exclusive；当前 macOS 已支持窗口定向的 shared 路线，限制和验收须按实际机制分别表述。

以上类型仅为本文展示方法，实际类仍为 App 和 Element，没有新增 Pointer 类。

## 验证及边界

npm run test:pointer：现有点击、双击、按钮、输入及映射回归。

npm run test:scroll：两个原生滚动区、子元素定位、四方向/半页、无 AX 画布、无额外点击或按键、错误参数、旧句柄与窗口移动。独立记录功能结果和 shared 桌面采样。

原件涉及 当前接口、点击与滚动的含义、坐标、观察与模式、通信协议、最小拖动：已接入，待实机验收、验收入口。

原件 `cua-programmatic-toolkit:docs/computer-use-pointer-design.zh-CN.md`。 版本 `0af43d32ff215562eaf1626cd483e70bc0df7df0`。 内容摘要 `e07273dfcb5c96bd`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/0af43d32ff215562eaf1626cd483e70bc0df7df0/docs/computer-use-pointer-design.zh-CN.md)

[同月目录](INDEX.md)
