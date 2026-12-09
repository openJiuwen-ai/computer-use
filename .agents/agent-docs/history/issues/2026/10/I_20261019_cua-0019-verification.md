---
topics: ["window-observation"]
relations:
  verifies: ["I_20261019_cua-0019"]
sources: ["cua_issues:windows/issues/CUA-0019/verification.md"]
---

# [Windows] 父窗观察中已读到的原生模态内按钮仍被按父窗判定为受模态阻挡 · 复验

CUA-0019 的复验。编目日期 2026-10-19 采用来源登记日期。

保留窗口标题前置假设、漏看wpscloudsvr导致的错误登录判断及额外原生动作探查、同名“新建”断言、只读脚本未初始化snapshot／错误id键和首次formal的顶层await编译错误。编译失败后的保存框重新观察后取消，旧轮仍failed；之后v2三轮连续通过。原生pilot-v4夹具退出失败及旧summary误标通过已用audit-correction明确纠正，记录只终止了路径已核验的自有PID22348；正式五例没有该清理失败。

归档清单与原始失败范围说明见evidence/20261019-C13-verification/manifest.json及README。固定C12的发现和Codex对照、C13候选分别独立保存。业务／桌面MCP响应与像素只保留本机，问题库只存其哈希、独立自有状态和脱敏摘要。归档152项哈希与隐私核验通过；文中本地链接另行完成检查。业务95调用在完成GUI清理后，元数据辅助缺少ctypes导入；后续新建只读MCP实例确认设置仍关闭，独立核对实际模块及运行驱动，原进程未测得的字段没有追溯补写。不完整归档副本单独保留并明确不作为验收依据。

本项可关闭为fixed；整体GA仍有GameInput无人恢复、摄像头媒体故障、Rich20/50业务宿主与CUA-0020读取缺口。当前正常前台和本项通过不替代这些条件。屏幕保活继续，未再次提权、提交或推送。

来源 `cua_issues:windows/issues/CUA-0019/verification.md`。

[复验对象 · \[Windows\] 父窗观察中已读到的原生模态内按钮仍被按父窗判定为受模态阻挡](I_20261019_cua-0019.md) · [同月目录](INDEX.md)
