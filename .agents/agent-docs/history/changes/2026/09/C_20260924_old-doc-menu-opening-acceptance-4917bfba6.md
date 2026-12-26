---
topics: ["input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/menu-opening-acceptance.zh-CN.md", "document-revision:3e0eb16d40edd9e0c55742670f12b8db11eb3181"]
---

# 菜单展开与主点击分离

研发或验收记录。日期 2026-09-24 采用来源标明的日期。

2026-09-24。OSWorld 第 8 题要求调整演示文稿文字颜色，轨迹暴露了一个公共接口缺口：颜色按钮同时公开主点击和展开菜单，但 Agent 只能调用前者。click() 可能应用当前颜色，并不代表打开色板。

新增 Element.openMenu()，表达“展开这个元素的菜单”。macOS 仅调用元素实际公开的 AXShowMenu，主点击仍保持原行为。没有声明、已禁用、目标身份变化或不满足桌面模式约束时明确报错；不会把失败的展开重放为点击、按键或鼠标输入。SDK、原生协议、接口文档和 Skill 同步提供这一操作。

## 验证及边界

316 项 TypeScript/MCP 测试、12 项原生协议测试、macOS 纯逻辑套件与类型检查通过。新增覆盖无参数校验、引用失效、窗口归属、自动后置观察、模式边界及失败后不重放。保留最小 AppKit 双动作控件，通过主动作计数、菜单计数和可见选项区区分两种操作。

最小原生 GUI 首轮 open-menu-native-gui 未通过：新启动的应用读取成功后，第一次普通 click 被进程身份校验拒绝，openMenu 尚未执行。36 次桌面采样无变化。保留该失败记录，并增加进程身份失败分项诊断；没有放宽身份条件或自动重试。随后新进程的 open-menu-identity-diagnostic 完整通过：主点击计数从 0 到 1，菜单计数仍为 0；展开后菜单计数到 1，截图出现 Choices；不支持和禁用控件被拒绝，计数保持不变。人工检查前三张目标窗口截图；132 次采样覆盖全过程，前台、鼠标、修饰键、剪贴板均未变化。

原件涉及 真实应用对照、验证范围与未解决项。

原件 `cua-programmatic-toolkit:docs/menu-opening-acceptance.zh-CN.md`。 版本 `3e0eb16d40edd9e0c55742670f12b8db11eb3181`。 内容摘要 `5523b0660b33b635`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/3e0eb16d40edd9e0c55742670f12b8db11eb3181/docs/menu-opening-acceptance.zh-CN.md)

[同月目录](INDEX.md)
