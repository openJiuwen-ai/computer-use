---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/computer-use-mvp.zh-CN.md", "document-revision:69e064292539d5602a2162f8beef998c5793062d"]
---

# Computer Use 第一版：最小可用方案

设计或调查。日期 2026-09-10 采用来源标明的日期。

读取应用状态可能后台启动应用，但不保证显示窗口 · skill；本会话打开 BOSS 后另做了 Raise · “打开应用”需要绕到 AX 动作 · open_app 明确启动/复用并请求激活，get_state 只观察

按键按应用定向发送，不能触发全局快捷键 · skill；本会话纯截图打开计算器时走了 Finder 应用目录 · Spotlight 等系统入口不好使用 · 键盘和坐标鼠标统一进入系统输入流

## 机制与选择

2026-09-10 · 设计提案，尚未实现驱动。

本稿为历史上的扁平 MVP 草案，已由 Computer → App → Element 接口规范替代。以下保留当时的取舍：扁平函数、文本 AX 树和“观察—操作—再观察”的循环。

原件 `cua-programmatic-toolkit:docs/computer-use-mvp.zh-CN.md`。 版本 `69e064292539d5602a2162f8beef998c5793062d`。 内容摘要 `3e8b95ce262d6cd1`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/69e064292539d5602a2162f8beef998c5793062d/docs/computer-use-mvp.zh-CN.md)

[同月目录](INDEX.md)
