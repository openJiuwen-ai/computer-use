---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#23"]
---

# 模态图像绑定完整性、Wireshark 行覆盖与退役

200 项回放的历史复盘。按来源文件或批次日期登记。

同物理窗截图因其他目录缺口失去坐标，另有 AXOutline 缺行及旧模态阻挡。

AX 行在原生响应中缺失。 操作者执行版本 ad071309，实际签名驱动 SHA e4618e52041ea1b4bd004b5e8a33c2a1326499ece7aa4ab2f9ab9a492f18ab23。它和 97bd532 的差异只有 MCP 操作提示及对应测试。原生 req24 与 req39 均读同一 Decode As 窗口 3、scope2、实例后缀 :2、AX 根 t119，各返回 20 节点，用时 49.0 和 51.0 毫秒，分别有约 1990 和 29992 毫秒请求预算。

模型后段的模态生命周期另查。 模型 req232/248 都是对主窗口 root0 的原生写入 begin，因之前观察到的模态身份无法重验而以 input_unavailable / effect=none 拒绝。此前的原生目录没有对那一确切旧模态给出正向退役事实。本次操作者图像丢坐标发生时，Decode As 仍明确存在；模型这两次拒绝发生在模态不再列出的后段。两项分别验收

Worker01 上使用独立 Wireshark 4.6.9、PID 49851、主窗 CG 3533、profile D13-062-offline。同一原始 724 字节捕获在初态实际显示 TCP 9999 Current=FTP。模型通过 GUI 将覆盖改成 HTTP，展开第 4 帧并看到 GET /health 和 Host: localhost:9999。独立重新打开 Decode As 确认 Current=HTTP，已持久化的真实 profile 也能离线得到同样 HTTP 字段。

来源 `cua_issues:historical/replay-200-mechanisms.md#23`。

[同月目录](INDEX.md)
