---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D13-062-wireshark-exact-modal-image-scope.zh-CN.md"]
---

# D13-062 Decode As 的 AX 行与图像坐标

原始问题快照 `D13-062-wireshark-exact-modal-image-scope.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

AX 行在原生响应中缺失。 操作者执行版本 ad071309，实际签名驱动 SHA e4618e52041ea1b4bd004b5e8a33c2a1326499ece7aa4ab2f9ab9a492f18ab23。它和 97bd532 的差异只有 MCP 操作提示及对应测试。原生 req24 与 req39 均读同一 Decode As 窗口 3、scope2、实例后缀 :2、AX 根 t119，各返回 20 节点，用时 49.0 和 51.0 毫秒，分别有约 1990 和 29992 毫秒请求预算。两份原始 AX 都没有可见的 FTP 或 9999 行。

模型后段的模态生命周期另查。 模型 req232/248 都是对主窗口 root0 的原生写入 begin，因之前观察到的模态身份无法重验而以 input_unavailable / effect=none 拒绝。此前的原生目录没有对那一确切旧模态给出正向退役事实。本次操作者图像丢坐标发生时，Decode As 仍明确存在；模型这两次拒绝发生在模态不再列出的后段。两项分别验收。模型原始日志 · 原生模态输入门槛


来源 `cua_issues:historical/source-records/replay-200-20261108/D13-062-wireshark-exact-modal-image-scope.zh-CN.md`。

[同月目录](INDEX.md)
