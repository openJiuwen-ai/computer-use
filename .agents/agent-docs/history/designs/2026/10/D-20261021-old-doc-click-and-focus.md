---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/macos-click-and-focus.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# [macOS] macOS 点击与焦点实现设计

设计或调查。日期 2026-10-21 采用来源标明的日期。

每次原生执行使用一个有类型的、请求内不可变的目标描述，复用现有绑定／窗口身份类型：

实际接收鼠标的窗口、点位及坐标变换 · 正确处理文档、菜单、弹出窗口和不同截图比例

## 验证及边界

建立无应用名依赖的测试窗口：允许／拒绝 first mouse 的控件、两个文档、文本框、非 key 面板及弹出窗口。记录每个事件真正到达哪个窗口／控件、内部 active／key／first responder 和系统前台变化。先复现首次 down 被消费及错误接收窗口，再实施准备能力。

原件涉及 1. 采用三条点击路线，共用焦点准备能力、路线选择、2. 分离目标、输入状态与结果、原生目标、焦点事实、就绪条件按操作区分。

原件 `cua-programmatic-toolkit:docs/proposals/v6/macos-click-and-focus.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `d04d4ef53cf79dba`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/proposals/v6/macos-click-and-focus.zh-CN.md)

[同月目录](INDEX.md)
