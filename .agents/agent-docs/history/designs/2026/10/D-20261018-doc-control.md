---
topics: ["project-evolution"]
relations:
  related: ["I_20261018_cua-0015"]
sources: ["cua_issues:windows/issues/CUA-0015/evidence/20261018-2354-paragraph-candidate/C8-rejected-candidate/docs/design/control.md"]
---

# v5 操作执行

设计或调查。日期 2026-10-18 采用来源文件或批次日期。

当前公开调用链是 Python Computer → App → Element → NativeController → 公共 Engine → 协议 5 原生单元。旧平台高层命令编排已退出生产入口，不会在失败时回退到协议 3。精确合同见后端协议和执行 SDD；旧链说明仅作历史对照。

固定意图与目标。 Python 校验参数、App 工作根和 Element 原始绑定。begin(write) 一次绑定原始意图及参数；后续原语不能替换目标、扩大范围或修改文字。

## 验证及边界

Windows 的显式粘贴在同一事务中发布完整 CRLF 文本格式族。已确认的多行 RichEdit20W／RICHEDIT50W 及其 WinForms 原生宿主，对带末尾 CR/LF 的输入另发布由同一文字生成的无样式 RTF；它保留文本的段落数、Tab、Unicode 及接收者当前格式，绕开原生纯文本消费丢失末尾段落的行为。格式选择来自已固定的实际键盘宿主类及多行状态，发送前仍校验该宿主及 UIA 编辑器身份。不会向其他编辑器添加该表示，也不改控件编辑样式、不追加按键或在效果不明后换路线重放。RTF 编码在清空剪贴板前完成，仍遵守原始数据备份、版本竞争和有界清理。

模型得到 dispatched 或 verified 以及局部效果说明；错误带有目标、是否可能产生效果和下一步。准备可能改变焦点／选区，即使正文输入未发送，也不能声称整个调用完全无影响。动作结束不自动读取无障碍树或图片。

原件 `cua_issues:windows/issues/CUA-0015/evidence/20261018-2354-paragraph-candidate/C8-rejected-candidate/docs/design/control.md`。 内容摘要 `2b9f8274da123743`。

[相关 · \[Windows\] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行](../../../issues/2026/10/I_20261018_cua-0015.md) · [同月目录](INDEX.md)
