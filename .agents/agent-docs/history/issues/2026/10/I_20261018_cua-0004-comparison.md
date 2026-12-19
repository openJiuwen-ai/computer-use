---
topics: ["window-observation", "build-runtime"]
relations:
  follows: ["I_20261017_cua-0004-fca0e3b4f"]
sources: ["cua_issues:windows/issues/CUA-0004/comparison.md"]
---

# [Windows] exclusive 下读取已观察到的原生日期日历弹窗，会失去该弹窗并返回窗口已关闭 · 对照

CUA-0004 的对照。编目日期 2026-10-18 采用来源登记日期。

真实菜单现象与 CUA-0004 的 exclusive 读取准备激活非激活表面机制一致，读路径 NativeReadBackend.PrepareRead(activate=true) 仍调用 Native.Foreground；返回失败前可见性已经改变，错误来自恢复后的可见性检查。Microsoft 官方扩展样式文档要求辅助技术避免程序化激活 WS_EX_NOACTIVATE 表面（2026-10-17 复核：。本次未直接拦截 SetForegroundWindow 或采集消息序列，因此真实 Explorer 的同根因归类为 likely；最小原生日历已有单变量 confirmed 证据。

真实 Explorer 的 Codex 菜单读取优于当前 toolkit；操作受外部 OSK 遮挡限制，不能标成 Codex 全链路通过。属性快捷键与取消验证属于相邻正常场景，不能作为原菜单读取问题已修复的依据。

证据：evidence/20261017-172329-explorer。宽屏原图与目录含无关用户窗口，仅留本机与哈希；问题库收窄后的菜单摘录、窗口样式、错误及独立属性窗口图。Codex 截图仅在工具历史观察，文件保留元数据。产品源码未修改。

来源 `cua_issues:windows/issues/CUA-0004/comparison.md`。

[原记录 · \[Windows\] exclusive 下读取已观察到的原生日期日历弹窗，会失去该弹窗并返回窗口已关闭](I_20261017_cua-0004-fca0e3b4f.md) · [同月目录](INDEX.md)
