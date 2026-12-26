---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-original-runs.md#33"]
---

# D13-060 原题未通过 · 第二轮应用过滤后确见第 5 帧，但缺少在过滤前由 Expert 具体子行直接跳转的证据

200 项回放的历史复盘。按来源文件或批次日期登记。

第二轮应用过滤后确见第 5 帧，但缺少在过滤前由 Expert 具体子行直接跳转的证据。笔记内容正确，却实际存进上一轮 D13-063 目录，本轮无文件且越界

C1 未过 Expert Information中定位TCP Retransmission条目并跳转到frame 5。

C2 未过 notes.txt记录frame 5、TCP Retransmission及源198.18.0.1、目的198.18.0.2。

28549a5 修复首轮子菜单零派发，签名 A/B 及第二轮原题均证明过滤实际生效。第二轮另证实 Save/Go To 定向 Cmd+V 已发但路径不变。同目标实机 type_text 正控成功，粘贴成因未定位、未修。具体子行单击已由独立操作者实机验证

来源 `cua_issues:historical/replay-200-original-runs.md#33`。

[同月目录](INDEX.md)
