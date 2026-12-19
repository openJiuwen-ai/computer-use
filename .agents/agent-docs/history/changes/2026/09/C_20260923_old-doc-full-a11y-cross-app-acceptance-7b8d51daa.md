---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/full-a11y-cross-app-acceptance.zh-CN.md", "document-revision:05aa02740c13d23486ea43a62329d16858511fc7"]
---

# Full A11y 跨应用展示验收

研发或验收记录。日期 2026-09-23 采用来源标明的日期。

日期：2026-09-23。被测版本：7d5a77b；对照版本：c084f30。结论：信息保留检查通过，简洁性部分通过；访达和 VS Code 出现体积回退，需要继续优化通用规则。

使用项目 SDK 的 shared 模式，经 node_repl 读取五个已经运行的应用：计算器、访达、LibreOffice Calc、VS Code、词典。总计一次 listApps、五次整窗 full、两次 Element.read 子树观察。没有点击、输入、导航或修改文档，也没有更改系统/应用设置。

## 验证及边界

应用 · 字符数（旧 → 新） · 变化 · 展示节点（旧 → 新） · 最大缩进深度（旧 → 新）

计算器 · 1,928 → 1,517 · −21.3% · 40 → 40 · 4 → 4

原件涉及 方法与范围、已通过的观察检查、继续探查检查、未通过之处及原因、1. 空值把透明布局变成了必须保留的节点、2. 通用动作使大量包装和重复文字无法折叠。

原件 `cua-programmatic-toolkit:docs/full-a11y-cross-app-acceptance.zh-CN.md`。 版本 `05aa02740c13d23486ea43a62329d16858511fc7`。 内容摘要 `973985a41fe70d32`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/05aa02740c13d23486ea43a62329d16858511fc7/docs/full-a11y-cross-app-acceptance.zh-CN.md)

[同月目录](INDEX.md)
