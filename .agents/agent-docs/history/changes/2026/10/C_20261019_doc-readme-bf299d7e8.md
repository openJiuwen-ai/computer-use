---
topics: ["verification"]
relations:
  related: ["I_20261019_cua-0019"]
sources: ["cua_issues:windows/issues/CUA-0019/evidence/20261019-C13-verification/README.md"]
---

# C13 验证范围与失败记录

研发或验收记录。日期 2026-10-19 采用来源文件或批次日期。

同会话按用户明确授权自验，产品C13冻结后执行。原生3个新进程完整链＋并列模态／owner改挂负例均通过，五个夹具正常退出。每个SDK实例实际98个源模块；WPS正式v2三轮、Outlook与业务MCP实际128个源模块，实际运行驱动路径与SHA均核对。窗口、元素、原surface保持绑定；父窗后台控件拒绝。

WPS原“暂不登录”强制提示本轮未再出现；实际验证采用同机制的自有文稿保存确认框：原父窗UIA子树包含IsModal=true窗口，原生owner链确认，modal进程与父窗进程不同。三次重置后的干净v2轮分别物理取消、显式Invoke取消、物理不保存；最后自有文稿与WPS测试窗均关闭，未保存文件或认证账号。新建页缺少结构正文时，实际观察原图并坐标点击“新建空白”，进入自有文稿后正确写入测试标记；这不是原登录提示的视觉兜底验收。

原件 `cua_issues:windows/issues/CUA-0019/evidence/20261019-C13-verification/README.md`。 内容摘要 `3097f260cb062b2e`。

[相关 · \[Windows\] 父窗观察中已读到的原生模态内按钮仍被按父窗判定为受模态阻挡](../../../issues/2026/10/I_20261019_cua-0019.md) · [同月目录](INDEX.md)
