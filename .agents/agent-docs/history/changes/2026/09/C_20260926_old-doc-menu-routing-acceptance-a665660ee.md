---
topics: ["target-binding", "foreground", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/menu-routing-acceptance.zh-CN.md", "document-revision:52c27a7e72e188838ce9a0de1c4289a7bad69b4a"]
---

# 后台应用菜单接收者：修复与验收

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

日期：2026-09-26。范围是应用菜单的窗口路由；没有增加模型 API，也没有针对 LibreOffice 名称分支。

## 验证及边界

运行原生检查：先 npm run build，再 node .test-dist/desktop/desktop-menu-routing.js 和 node .test-dist/desktop/desktop-menus.js。夹具为独立测试应用，仅操作自己的窗口。

应用支持真正的原生窗口聚焦 · 后端准备 Beta，只增加 Beta 的菜单计数

原件 `cua-programmatic-toolkit:docs/archive/acceptance/menu-routing-acceptance.zh-CN.md`。 版本 `52c27a7e72e188838ce9a0de1c4289a7bad69b4a`。 内容摘要 `960e020d112859e6`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/52c27a7e72e188838ce9a0de1c4289a7bad69b4a/docs/archive/acceptance/menu-routing-acceptance.zh-CN.md)

[同月目录](INDEX.md)
