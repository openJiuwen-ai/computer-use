---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-mvp-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 控件展示 MVP：OSWorld 实际任务回归

研发或验收记录。日期 2026-09-23 采用来源标明的日期。

输入接收者与目标文档不一致。 多文档状态下，部分原生按钮能推进正确窗口，但文本框点击、输入、快捷键仍不能确认目标接收者。需要证明真实输入响应链已建立；不能因为节点 reports focus 或 AX 调用成功就直接派发。

应用菜单与窗口内容可能属于不同文档。 第 6 题读取 Impress 时，Format/Edit 菜单包含另一 Writer 文档的选项；macOS 菜单是应用级资源，当前呈现尚不能把它当作所选窗口的确定命令集。执行保护拒绝了错误路由，但观察本身仍可能误导模型。这项没有在本轮修复。

## 验证及边界

产品构建及 npm run check 通过。

最终编译产物上的全部 TypeScript/MCP 测试：288 通过，0 失败。

原件涉及 方法与边界、任务结果、本轮发现与修复、观察身份与参数纠错、后台窗口准备限制、视口变化的差量展示。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-mvp-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `521b28f62ae7483e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/osworld-mvp-acceptance.zh-CN.md)

[同月目录](INDEX.md)
