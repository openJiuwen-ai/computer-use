---
topics: ["target-binding", "window-observation", "agent-integration"]
relations:
  follows: ["I_20261017_cua-0010"]
sources: ["cua_issues:windows/issues/CUA-0010/diagnosis.md"]
---

# [Windows] 语义查询把宿主内的 Window 子内容当作独立窗口跳过，已观察按钮按名称查找失败 · 定位

CUA-0010 的定位。编目日期 2026-10-17 采用来源标明的日期。

计算器宿主 HWND=1052000、PID=18044、class=ApplicationFrameWindow；内容 HWND=19598766、PID=21392、class=Windows.UI.Core.CoreWindow，GetParent=1052000、GetAncestor(GA_ROOT)=1052000、style=0x54000000（含 WS_CHILD）。只读探针不激活或注入输入。

正式 toolkit 原始节点显示内容 ControlType.Window，NativeWindowHandle=19598766，FrameworkId=XAML，Window.IsModal unsupported；不是把未知模态写成 false。内容树已有真实按钮。目录不提供该子 HWND 的独立 App.window 入口。

src/computer_use/execution/query.py::TargetQuery.resolve 在匹配节点前先跳过 root 之外的 window/sheet；唯一 Windows 例外 _inline_modal 要求 modal is True 且 nativeWindowHandle==0。因此计算器的非模态/不支持 WindowPattern 的原生子内容必定被跳过；加入窗口名称锚点也在匹配前被排除。_contents 原始采集、全树展示和元素引用操作可以到达同一按钮，排除提供方未暴露、压缩删掉或按钮 disabled。

来源 `cua_issues:windows/issues/CUA-0010/diagnosis.md`。

[原记录 · \[Windows\] 语义查询把宿主内的 Window 子内容当作独立窗口跳过，已观察按钮按名称查找失败](I_20261017_cua-0010.md) · [同月目录](INDEX.md)
