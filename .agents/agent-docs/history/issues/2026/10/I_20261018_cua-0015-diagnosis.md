---
topics: ["input-routing"]
relations:
  follows: ["I_20261018_cua-0015"]
sources: ["cua_issues:windows/issues/CUA-0015/diagnosis.md"]
---

# [Windows] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行 · 定位

CUA-0015 的定位。编目日期 2026-10-18 采用来源标明的日期。

失败在原生 RichEdit Unicode 纯文本粘贴消费路线，不由 C6 新增 CRLF 规范化引入。原始 LF 是测试适配器提供的控制变量，不冒称已运行旧安装 9133 的完整 SDK 基线。DLL 内部为何省略末段分隔符仍未知，未逆向其私有实现；也没有据此泛化至 RichEdit 4、现代 Notepad 或 Web。

上述初期实验的提供方边界是本机 WinForms 承载的 RichEdit20W 原生粘贴路线，当时尚未用纯 Win32 子窗口进一步分离宿主与 DLL 内部责任；后续补证见下文。

微软官方说明 RichEdit 的版本和内部换行表示存在差异，且支持 Unicode 文本剪贴板；这不能单独证明末尾换行应丢失或本项目可静默改变输入语义：Rich Edit 概述、Rich Edit 剪贴板操作。结论以上述实测因果对照为依据。

来源 `cua_issues:windows/issues/CUA-0015/diagnosis.md`。

[原记录 · \[Windows\] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行](I_20261018_cua-0015.md) · [同月目录](INDEX.md)
