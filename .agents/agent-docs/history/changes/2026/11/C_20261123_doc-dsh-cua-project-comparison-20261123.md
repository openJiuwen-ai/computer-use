---
topics: ["window-observation"]
sources: ["cua-docs:dsh-windows-cua-project-comparison-20261123.zh-CN.md"]
---

# [Windows] Windows CUA 对照：DSH 哪些机制能解决本项目的问题

研发或验收记录。日期 2026-11-23 采用来源标明的日期。

2026-11-23。对照 DSH 0.2.3-alpha.2（4b399c39a6d1）、本项目工作树 fcd294b9、官方 main（c0e29a0f）和 develop（3871764d）。两条官方分支均已与 upstream 远端核对。11 月 16–17 日的 Windows 11 26200 实机问题和计时按原版本引用。功能判断以公开调用能交付的行为为准，效率判断区分 Windows 本机、跨网回传和 Agent 日志落盘。DSH 版本与部署 · [本项目 Windows 集成与实机验收][pr]

最适合引入的是截图按内容去重。最值得做性能实验的是单次窗口读取中的重复 UIA 探测，以及对远程截图设置编码字节预算。 DSH 的已安装应用目录也能补一个用户可见的缺口，但本项目主线已能按名称、AUMID、执行别名或明确 exe 路径查找并启动。两个产品在读树范围、元素引用和写后反馈上的承诺不同，现有证据不支持整体替换 Windows 驱动。[本项目应用查找][shell] · [本项目 Windows 集成][pr] · [DSH 窗口树][dshtree]

## 验证及边界

经典 Edit 把两行粘成一行；RichEdit 吞末尾段落 · 多行 Edit 同一控件只改 LF/CRLF，连续三轮分别实际显示一行/两行，UIA 文字却可能看似正确。RichEdit 的「头、空行、尾、末尾换行」实测从四行变三行。主线在剪贴板发布时规范化 CRLF，对合格的富文本接收者单独处理段落终止符。 · DSH 纯文本直接编码原文并发 Ctrl+V，缺少两个针对性处理。有单独的 CF_HTML 编码能力，可作为富文本粘贴的新功能。用 DSH 的 typeText 代替粘贴会把换行和 Tab 变成实际 Enter/Tab，在表单里可能提交或切换字段。

DateTimePicker 报可写，SetValue 返回成功但日期未变 · 同一 HWND 的直接 COM、MCP 与夹具 Value 对照确认了假成功。历史处置为接受指定格式和样式下的直接 setter 限制，三组视觉字段编辑包括闰日、月末；直接 setter 未修好。 · DSH 的 setValue 检查只读标志，调用 ValuePattern 后即返回；这条路径没有读回真实日期。可借鉴它对选区的事后核对方式，为能可靠观察的具体机制核对效果。业务成功仍按实际控件值或回调确认。日期诊断 · 历史处置 · DSH SetValue

原件 `cua-docs:dsh-windows-cua-project-comparison-20261123.zh-CN.md`。 内容摘要 `66e41ae200ac4362`。

[同月目录](INDEX.md)
