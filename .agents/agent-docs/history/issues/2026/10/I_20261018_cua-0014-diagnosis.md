---
topics: ["input-routing", "foreground"]
relations:
  follows: ["I_20261018_cua-0014"]
sources: ["cua_issues:windows/issues/CUA-0014/diagnosis.md"]
---

# [Windows] 非激活弹窗的坐标点被遮挡时，正确拒绝输入却错误报告需要前台激活 · 定位

CUA-0014 的定位。编目日期 2026-10-18 采用来源标明的日期。

2026-10-18，C6-source-20261018，用户已授权本会话冻结后自行验收。此项是 CUA-0004 相邻回归新发现的诊断问题，不是原来的“读取激活并关闭日历”故障再次出现。

日志事实：007 的 App.click 在输入前拒绝；popup 仍可完整读取；foreground=199152 / CabinetWClass，可见；popup=7802248、owner=199152、exstyle=0x08200000；GetGUIThreadInfo 的 capture/menuOwner 为空。请求点的 WindowFromPoint 是 OSK 1114408，故应继续拒绝。对 OSK 的 SDK Window.Close 后，同一点独立查询变为 popup，下一次有效鼠标请求打开 README 属性。

源码解释：NativePointerWin32.cs Read 的 route 同时依赖原生命中、capture、PointerForeground；返回的 Foreground 只表示 popup HWND 自身是不是前台，不能拿它替代 owner 的指针就绪，更不能声称 popup 已拥有键盘前台。NativePointer.cs Inspect 对所有 !Ready 只报告 foreground pending；准备分支 (168–174 附近) 再不区分原因调用 Activate，之前已设置 r.Effect=true。

来源 `cua_issues:windows/issues/CUA-0014/diagnosis.md`。

[原记录 · \[Windows\] 非激活弹窗的坐标点被遮挡时，正确拒绝输入却错误报告需要前台激活](I_20261018_cua-0014.md) · [同月目录](INDEX.md)
