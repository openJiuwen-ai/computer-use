---
topics: ["window-observation"]
relations:
  related: ["I_20261018_cua-0006"]
sources: ["cua_issues:issues/CUA-0006/evidence/20261018-B-sync-diagnosis/b-observation-window-state.md"]
---

# B：窗口截图状态采样交接

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

日期：2026-10-18。仅观察实现与离线测试；B 未操作 GUI、启动 MCP worker、Raise 窗口或修改控制实现。真实桌面复验由 A 执行。

窗口 capture 可选携带 windowState = {sampledAt, onScreen, ownerForeground}。两个布尔值允许 null；旧后端缺失该对象时保持旧行为。

## 验证及边界

合计 63 项，协议测试另比较 1299 份冻结历史输入。新测试覆盖缺失/null/真假状态、错误类型与额外字段、时间边界、不可变性、字节/ID保留、未知图无权限、正文/caption分工与 overview 来源状态。

正式 build 成功并完成 ad hoc 签名（identifier local.computer-use.driver）。可供 A 重启正式 MCP worker 后验收的二进制：

原件涉及 结果与边界、修改文件、离线验证、A 独立复验重点。

原件 `cua_issues:issues/CUA-0006/evidence/20261018-B-sync-diagnosis/b-observation-window-state.md`。 内容摘要 `a8b32341faa751cb`。

[相关 · \[macOS\] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界](../../../issues/2026/10/I_20261018_cua-0006.md) · [同月目录](INDEX.md)
