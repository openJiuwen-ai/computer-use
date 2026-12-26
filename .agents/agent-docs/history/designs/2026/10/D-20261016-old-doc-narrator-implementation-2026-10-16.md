---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-narrator-implementation-2026-10-16.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# [Windows] Windows 讲述人：实现机制与本项目可借鉴方案

设计或调查。日期 2026-10-16 采用来源标明的日期。

讲述人的核心值得分成四部分理解：UIA 对象和文本范围、独立的阅读位置、事件驱动的状态更新、按控件和情境组织的输出。本机组件还包含 UIA Remote Operations 的代码痕迹，并采用 UIAccess 部署。把这些部分分别对照，才能解释它与简单的整树枚举器为什么表现不同。

对本项目，优先研究 TextPattern2 的插入点证据，以及有截止时间的事件辅助等待；保留现有对象身份、Raw 事实、固定窗口和输入校验。Remote Operations 适合单独做读取性能实验。直接调用讲述人的内部 DLL、依赖它的快捷键状态，或者仅仿照声明 UIAccess，都不能构成现有故障的可靠修复。

## 机制与选择

2026-10-16。调研范围为 Windows 内置讲述人（Narrator）的观察、文本导航、交互、输出和部署条件。依据包括 Microsoft 官方文档、Microsoft UIA 开源库、Chromium 的提供方说明，以及本机文件的只读静态检查。当前后端状态按本工作区源码核对；本次产出为研究记录，没有变更生产实现。

后续已补充三个子代理使用 REA 的本机函数逆向，提供版本、公共符号匹配、函数地址与 Evidence 标识。本文原有字符串／模板观察继续保留其证据等级；函数逆向也不等于运行跟踪。

## 验证及边界

先建立独立本地窗口，再回到 Outlook／腾讯会议；每项同时检查实际界面和无关区域约束：

正文与插入点：普通 Edit、RichEdit、浏览器富文本，覆盖未聚焦、聚焦、空／非空选区；比较 UIA 原始对象、GetCaretRange、讲述人阅读位置与实际输入结果。插入点信息缺失时明确报告，不能由空选区推断。

原件 `cua-programmatic-toolkit:docs/research/observation/windows-narrator-implementation-2026-10-16.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `eb8ab5c88683ba87`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/observation/windows-narrator-implementation-2026-10-16.zh-CN.md)

[同月目录](INDEX.md)
