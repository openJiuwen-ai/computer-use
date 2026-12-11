---
topics: ["input-routing", "foreground", "window-observation"]
relations:
  verifies: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/verification.md"]
---

# [Windows] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产生可确认效果 · 复验

CUA-0009 的复验。编目日期 2026-10-19 采用来源登记日期。

本修复建立了独占桌面下可验证的恢复路线。GameInput最初为何成为前台、具体系统拒绝条件、完整性/UIAccess/PPL状态仍未知；访问拒绝不证明这些属性。未停止服务、改前台锁/电源策略、提升驱动权限、附加输入队列或伪造Alt。系统菜单及Escape接收者仍需当前会话、受保护路径、进程及窗口生命周期、前台/焦点/捕获等证据；不关闭预先可见菜单，不向未知窗口发送Escape。部分接受只释放自有keyup并停止。共享模式及仅恢复截图的路线不进入恢复。

本轮未重新完成Codex同条件对照；历史C6/C15对照不扩展为本候选的对照结论。插件安装/宿主发布集成也未重验。本机其它版本/桌面环境、原生提供方未暴露的控件仍需要相应验收。CUA-0012摄像头媒体故障与CUA-0020间歇遗漏复选框保持diagnosing；当前一次读到摄像头不等于遗漏已修复，未宣称整体GA完成。

所有原始失败均保留在本机目录，没有以重试成功覆盖原始记录。初始候选未通过：系统菜单关闭后延迟激活原owner；GameInput进程查询返回5而导致恢复前置退出；准备耗尽软预算返回非法空节点图；切换期间临时空前台被误报桌面丢失。F候选已实际恢复，但UIA SetFocus仍耗时约2秒；G在已确认不可查询的隐藏前台下优先采用受控Shell，避免该等待。

来源 `cua_issues:windows/issues/CUA-0009/verification.md`。

[复验对象 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](I_20261017_cua-0009.md) · [同月目录](INDEX.md)
