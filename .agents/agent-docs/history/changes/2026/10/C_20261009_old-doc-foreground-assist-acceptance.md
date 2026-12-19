---
topics: ["foreground", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/foreground-assist-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# [macOS] macOS 临时前台辅助验收（2026-09-26）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

进一步尝试过将明确可写的 AXSelectedText 用于定向编辑，避免依赖键盘焦点。原生夹具支持替换选中文字、保留未改文字的样式和识别 setter 不生效；真实副本也曾通过直接写入公式并点击 Accept 得到 B12=4852。但在后续替换已有公式文本时，LibreOffice 测试进程退出。系统崩溃报告的栈包含 AquaA11yTextWrapper setSelectedTextAttributeForElement → AccessibleEditableTextPara::replaceText → ImpDeleteSelection，属于应用提供的 AX 文本修改实现崩溃，不是普通输入超时。

因此撤回了扩大 AXSelectedText 输入范围的实验，未纳入正式实现，也没有以应用名屏蔽这条新路线。现有普通单行值控件的受限替换逻辑保持原状。实验代码只保存在忽略的证据目录；正式后端已重新构建。不能因为可写能力为 true、一次原生调用成功或模拟夹具通过，就推断所有应用的文字节点都支持可靠的原子替换。Apple 文档定义的是所选文字属性；本机 SDK 的 AXAttributeConstants.h 还将它标为只读，实际应用额外提供的 setter 必须单独验证其行为。

## 机制与选择

运行：COMPUTER_USE_FOREGROUND_ASSIST=1 npm run test:foreground-assist。

夹具包含两个工作窗口，目标字段只在应用真正活动且其 NSWindow 为 key window 时接受 AXFocus；文字通过正常 AppKit 键盘处理，未自行把事件改投目标。另一个字段始终拒绝聚焦，确保不能错误输入其他控件。

## 验证及边界

在新的原始文件副本上，用配置中的 deepseek-flash 完成“从表格提取 GPT-4 结果并插入报告”：49 次工具调用、0 次工具错误，306 秒自然结束。逐项复核全部调用代码与结果，并查看 19 张不同截图。模型通过正常打开文件流程输入含中文路径，定位 Main Results，在其下插入 12×2 表格，再直接对 24 个单元格调用 Element.typeText。内部编辑器准备由后端完成，没有丢字、错位或写到另一文档。

保存后的独立只读核验 6 项全部通过：源 XLSX 字节不变；24 项与界面四位小数值一致，包含 0.0000、0.0910；表位于 Main Results 章节；原正文与旧表保留；恰有一张新增表。截图中的长表头换行但可读。模型本轮没有 GUI 重载；保存文件核验不能写成已通过 GUI 重载，也没有证明所有非目标格式完全相同。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/foreground-assist-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `b6233d5c636fbde3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/foreground-assist-acceptance.zh-CN.md)

[同月目录](INDEX.md)
