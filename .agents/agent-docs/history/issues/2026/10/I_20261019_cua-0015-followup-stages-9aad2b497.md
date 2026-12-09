---
topics: ["input-routing"]
relations:
  follows: ["I_20261018_cua-0015"]
sources: ["cua_issues:windows/issues/CUA-0015/issue.md#L34"]
---

# [Windows] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行 · 调查与处置补记

原卡 `CUA-0015` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 状态历史

按原卡更新日编目，段落未给出独立日期。

2026-10-18 同会话测试／优化：根据用户自行验收授权拆分；初始诊断 ready。SDK 原始失败与原生机制证据均保留，不将拆分当作 CUA-0005 全部验收已完成。

2026-10-18 C8／C9：无样式 RTF 候选能保留末行，但中文脚本字体绑定与原生纯文本不同，已拒绝并移除。C9 改用纯 Unicode 文本，在原生模式确认及持续复核下编码末段终止符；源码和驱动已冻结，进入 verifying，同一会话继续按原验收条件复核。实现和未完成条件见 fix.md，暂不填写 resolution / fixed_version。

2026-10-19 C15：补齐同一原生Unicode宿主的业务验收，关闭为fixed。固定当前集成C13候选，标准源码MCP中的三个重置执行环境、三个新TinyRetroPad进程及三个不同驱动进程，实际控件均RICHEDIT50W／IsWindowUnicode=true。中文、emoji、空白行、末段、选区5..8插入、前后文、两项单次撤销及模式保持均通过；原图人工核对与独立原生文本／行数一致。6次请求粘贴、0次重放，测试文稿未保存、进程已清理。C9的原生20W／50W机制与模式验证保留，C13同版本全量回归仍有效；C15没有生产代码改动。见验收及证据。GameInput的显式桌面准备未集成后端，不随本项关闭。

原件 `cua_issues:windows/issues/CUA-0015/issue.md#L34`。

[原记录 · \[Windows\] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行](I_20261018_cua-0015.md) · [同月目录](INDEX.md)
