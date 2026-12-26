---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/guides/windows-development-handoff.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# [Windows] Windows 开发交接

研发或验收记录。日期 2026-10-14 采用来源标明的日期。

能 SSH，但树／截图／输入不可用 · 运行在 Session 0 还是登录用户的交互桌面；本机 Agent 应从普通桌面终端启动

输入显示 dispatched，界面没变化 · 屏幕是否亮起、解锁、实时刷新；前台及接收窗口、UIPI、控件真实状态；不要直接重放

## 验证及边界

C# 原生读取、窗口选择 · WPF／WinForms 属性、文本、选区、Raw-only 节点、嵌入对象；同名、无标题、owned、隐藏再显示、销毁重建的窗口选择 · 虚拟化集合和复杂表格不是所有内容一次返回；空壳树不能证明正文不存在

读取隔离与截图 · 慢／阻塞 provider、树空或失败时的独立截图、WGC 遮挡窗口捕获；保留准确窗口而使旧引用失效 · 读取不能为“补正文”偷偷激活窗口；受保护、挂起、最小化界面仍有限制

原件涉及 1 接手时先确认代码状态、2 在 Windows 本机启动和调试、3 架构和代码入口、4 当前读取流程、5 当前操作流程和必须保留的约束、6 最近开发内容和验收证据。

原件 `cua-programmatic-toolkit:docs/guides/windows-development-handoff.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `0bac71c8435e46c3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/guides/windows-development-handoff.zh-CN.md)

[同月目录](INDEX.md)
