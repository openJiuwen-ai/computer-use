---
topics: ["build-runtime"]
sources: ["cua_issues:historical/replay-200-original-runs.md#30"]
---

# D13-028 原题未通过 · 模型把未提交改动直接带到 release，随后仅切换提交勾选

200 项回放的历史复盘。按来源文件或批次日期登记。

模型把未提交改动直接带到 release，随后仅切换提交勾选。原草稿字节仍一致，但实际没有暂存或恢复，只有切分支通过

C1 未过 暂存后 Changes 列表为空，Stashed Changes 列表中出现一条暂存记录。

C3 未过 恢复暂存后 Draft Changes 列表中暂存记录消失，Changes 列表重新出现 draft.txt。

C4 未过 恢复后 draft.txt 工作树内容为「draft v2 未提交」，与暂存前一致。

来源 `cua_issues:historical/replay-200-original-runs.md#30`。

[同月目录](INDEX.md)
