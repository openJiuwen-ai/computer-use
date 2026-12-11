---
topics: ["window-observation", "performance"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#46"]
---

# 文件面板写入长尾与写后观察预算

200 项回放的历史复盘。按来源文件或批次日期登记。

打开文件面板时准备和回读耗尽预算，真实面板存在但写后响应未交付所需图像。

D12-057 在 Worker01 以当前 e1dae3b 和签名 macOS 驱动完成。34 次实际 execute 的回包累计约 394 千字符，45 个图像内容块，工具中位耗时 6.57 秒。归档有 90 个 PNG 文件，文件数与模型回包图片数分开统计。整轮 383.76 秒，34 次 execute 总耗时约 263.82 秒。项目与成片结果已独立核对

按原复现点查派发、观察时间预算和可选采图阶段。

来源 `cua_issues:historical/replay-200-mechanisms.md#46`。

[同月目录](INDEX.md)
