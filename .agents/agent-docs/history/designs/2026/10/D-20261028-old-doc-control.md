---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/design/control.md@9afcc2ed2c99", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# v5 操作执行

设计或调查。日期 2026-10-28 采用Git 提交日期。

当前公开调用链是 Python Computer → App → Element → NativeController → 公共 Engine → 协议 6 原生单元。旧平台高层命令编排已退出生产入口，不会在失败时回退到协议 3。精确合同见后端协议和执行 SDD；旧链说明仅作历史对照。

固定意图与目标。 Python 校验参数、App 工作根和 Element 原始绑定。begin(write) 一次绑定原始意图及参数；后续原语不能替换目标、扩大范围或修改文字。

## 验证及边界

Windows 的显式粘贴在同一事务中发布完整 CRLF 纯文本格式族。已确认的多行 RichEdit20W／RICHEDIT50W 及其 WinForms 原生宿主，对末尾 CR/LF 输入读取 EM_GETEDITSTYLE 和 EM_GETTEXTMODE；富文本模式且未开启 SES_EMULATESYSEDIT 时，临时文本再编码一个 CRLF，作为该原生消费路线会省略的片段终止符。纯文本模式或系统 Edit 模拟不加终止符。模式读取有界，发送前持续复核模式、实际键盘宿主、多行状态及 UIA 编辑器身份；消息查询后的原生接收者也重新核验。

Windows paste 的临时文本采用消息窗口拥有的延迟呈现。一次 Ctrl+V 后，在原期限内至多等待2500ms，以原生剪贴板读取者与固定接收窗口／焦点的匹配证明数据交付，并等待消费者释放剪贴板锁后恢复原内容；自身呈现导致的版本变化保留明确谱系。返回交付事实不表示控件已插入、提交或保存。未知读取者、其他程序抢先物化、原消费者消失或等待超限均保留交付未确认的具体说明；完整 chord 与清理成功仍可返回 dispatched，不得伪造已确认交付或触发重放。更新的外部剪贴板内容不被旧备份覆盖。资源清理无法确认时退役原生输入会话。

原件 `cua-programmatic-toolkit:docs/design/control.md@9afcc2ed2c99`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `88ab5f489f9e09c2`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/design/control.md)

[同月目录](INDEX.md)
