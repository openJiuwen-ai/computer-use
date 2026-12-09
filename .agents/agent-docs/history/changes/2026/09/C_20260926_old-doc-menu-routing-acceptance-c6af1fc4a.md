---
topics: ["target-binding", "foreground", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/menu-routing-acceptance.zh-CN.md", "document-revision:bb05383973922fb3c17bf3c547db26bc09b8b9cb"]
---

# 后台应用菜单接收者：修复与验收

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

日期：2026-09-26。范围是应用菜单的窗口路由；没有增加模型 API，也没有针对 LibreOffice 名称分支。

窗口内按钮通常有自己的原生对象和回调，应用菜单则可能经由应用级响应链，或保存某个文档的回调。两者不能套用同一项“设置主窗口成功即可执行”的判断。

## 验证及边界

运行原生检查：先 npm run build，再 node dist/tests/desktop-menu-routing.js 和 node dist/tests/desktop-menus.js。夹具为独立测试应用，仅操作自己的窗口。

应用支持真正的原生窗口聚焦 · 后端准备 Beta，只增加 Beta 的菜单计数

原件 `cua-programmatic-toolkit:docs/menu-routing-acceptance.zh-CN.md`。 版本 `bb05383973922fb3c17bf3c547db26bc09b8b9cb`。 内容摘要 `739156c463170bea`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/bb05383973922fb3c17bf3c547db26bc09b8b9cb/docs/menu-routing-acceptance.zh-CN.md)

[同月目录](INDEX.md)
