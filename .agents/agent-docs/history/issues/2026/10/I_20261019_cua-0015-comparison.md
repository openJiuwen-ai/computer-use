---
topics: ["input-routing"]
relations:
  follows: ["I_20261018_cua-0015"]
sources: ["cua_issues:windows/issues/CUA-0015/comparison.md"]
---

# [Windows] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行 · 对照

CUA-0015 的对照。编目日期 2026-10-19 采用来源登记日期。

正式入口现在可用。通过mcp_node_repl_js按官方说明导入@oai/sky，对象与文档导出一致，list_windows()实际返回10个窗口；没有执行输入、输出窗口标题或复用本项目对象。读取的说明包为26.1007.71326，实际helper／运行包版本没有可核验证据，明确未知。

已读完整Skill、guidance、confirmations及API。公开支持API有type_text、set_value与press_key，没有直接paste(text)或剪贴板发布接口。前两者与本项目剪贴板插入合同不同。可以另行设计“在界面复制已知文本→CtrlV”的间接实验，但本批没有执行，不据缺少直接API断言所有对照都不可能，也不将未运行路线算作通过。

因此本项精确剪贴板语义的同场景Codex对照仍未验证，当前仅确认正式入口及接口边界。核查证据。本项目固定C13的三轮业务宿主输入结果见verification.md，两类证据不互相替代。

来源 `cua_issues:windows/issues/CUA-0015/comparison.md`。

[原记录 · \[Windows\] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行](I_20261018_cua-0015.md) · [同月目录](INDEX.md)
