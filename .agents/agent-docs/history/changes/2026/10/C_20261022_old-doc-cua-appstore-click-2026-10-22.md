---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/cua-appstore-click-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# cua-driver 点击 App Store Updates：实际执行路线

研发或验收记录。日期 2026-10-22 采用来源文件或批次日期。

点击成功；真正执行的是对原生 AXRow 写入 AXSelected=true。 本次 click(action="press", element_token=...) 并没有执行 AXUIElementPerformAction(row, AXPress)，也没有通过坐标、窗口定向鼠标或 HID 完成导航。

证据形成同一次请求的闭环：输入是 Updates 行的 token；原生调用栈为 perform_ax_click → select_nearest_container → set_bool_attr_true → AXUIElementSetAttributeValue；该属性写入返回 0；随后新树显示该行从未选中变成选中，截图从 Discover 页面切换到了 Updates 页面。

## 机制与选择

2026-10-22（Asia/Shanghai）。按用户要求，独立子 Agent 使用本地已安装的 cua-driver 对 App Store 的 Updates 入口做导航测试，并记录末端原生调用。没有修改本项目生产代码、安装软件或点击任何下载／更新按钮。

## 验证及边界

根目录：.artifacts/cua-appstore-click-20261022/。

identity.json、npm-*-metadata.json、npm-*-provenance-*.json、source/manifest.json：实际文件哈希及发布源码证据。

原件 `cua-programmatic-toolkit:docs/research/control/cua-appstore-click-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `0ea3b145b62cbc12`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/cua-appstore-click-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
