---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-read-acceptance-2026-10-13.zh-CN.md", "document-revision:033ceb3744a0f9596bc1b47bff21ffcf8eba3b06"]
---

# [Windows] Windows 读取实现与验收

研发或验收记录。日期 2026-10-13 采用来源标明的日期。

2026-10-13。对应当前 Windows 读取设计。本轮修改生产 C# 读取、原生事实编码和 Python 观察展示；不改变 Agent API，不增加自动读树，不改输入路线、桌面模式或前台恢复策略。没有按应用名称增加兼容特判。

Windows 11，OS 10.0.26200，UIAutomationCore 7.2.26100.1；x64 .NET Framework 编译器 4.8.9221，CLR 4.0.30319.42000。

## 机制与选择

原先每个 child／parent 引用都会沿祖先链寻找 HWND，随后保留与读取又重复进行，设置窗口常达到 2500 ms 软预算，返回部分内容。

读取现在以实际观察到的关系保留对象，只检查其直接声明的 HWND 是否已知越出工作窗口；无 HWND 时明确保留 observedRelation，反向 parent 边不自动扩大遍历。会自动跟随的标签仍需要窗口归属证明。真正的对象操作继续用 Node() 验证即时 RuntimeId 与窗口祖先，不把关系缓存当输入授权。

## 验证及边界

以下是最终 Windows 原生编译程序的两次连续读取；耗时仅指 inspect(nodes) 时间，不含构建、任务启动、SSH、Python 展示或整条模型工具调用。数字是样本实测，不是统计性能基准。

WPF 已知内容窗口 · 48／48 · 511／384 ms · 两次均 0／无 · 17 项断言通过

原件 `cua-programmatic-toolkit:docs/research/observation/windows-read-acceptance-2026-10-13.zh-CN.md`。 版本 `033ceb3744a0f9596bc1b47bff21ffcf8eba3b06`。 内容摘要 `fece561a67d626a0`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/033ceb3744a0f9596bc1b47bff21ffcf8eba3b06/docs/research/observation/windows-read-acceptance-2026-10-13.zh-CN.md)

[同月目录](INDEX.md)
