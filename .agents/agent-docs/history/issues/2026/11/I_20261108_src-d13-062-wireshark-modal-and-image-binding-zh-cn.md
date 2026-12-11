---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D13-062-wireshark-modal-and-image-binding.zh-CN.md"]
---

# D13-062 · Wireshark 的模态结束与坐标证据

原始问题快照 `D13-062-wireshark-modal-and-image-binding.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

Worker01 上使用独立 Wireshark 4.6.9、PID 49851、主窗 CG 3533、profile D13-062-offline。同一原始 724 字节捕获在初态实际显示 TCP 9999 Current=FTP。模型通过 GUI 将覆盖改成 HTTP，展开第 4 帧并看到 GET /health 和 Host: localhost:9999。独立重新打开 Decode As 确认 Current=HTTP，已持久化的真实 profile 也能离线得到同样 HTTP 字段。原捕获 SHA、inode、大小和 mtime 保持一致。

模型的真实 Save 前，req174 报 Decode As 原生 root 5、scope 4、CG 3570 为当前模态。保存派发后 req181 只剩未确认的原生窗口，随后目录多次不再列出该窗，也没有返回正向 ended。主窗定向点击在 req232、248 的原生 begin 即停止，零请求输入。显式全局点击落在确认的主窗 HTTP 树，实际展开该树。稍后 req343 首次明确原先 root 5、6 已结束，同一会话未重置。另一次对旧 HTTP 元素的操作因角色身份边界失效，属于独立拒绝。模型与原生时间线


来源 `cua_issues:historical/source-records/replay-200-20261108/D13-062-wireshark-modal-and-image-binding.zh-CN.md`。

[同月目录](INDEX.md)
