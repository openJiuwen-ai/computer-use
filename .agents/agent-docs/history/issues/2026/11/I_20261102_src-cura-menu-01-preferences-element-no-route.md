---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CURA-MENU-01-preferences-element-no-route.md"]
---

# CURA-MENU-01：Preferences元素无路线而坐标展开

原始问题快照 `CURA-MENU-01-preferences-element-no-route`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

状态：已修复并合入当前会话分支 a7798070；原元素首次点击实机通过，相关原生/菜单回归及签名构建通过。

原记录（2026-10-29历史过程保留）：D15-052的066对元素30（menu bar、&Preferences）click返回none；067 fresh图后068坐标(346,41)明确展开Configure Cura菜单。当时原系统声明、命中及owner关系未知，不能仅凭坐标成功证明守卫错误；与Generic子菜单、路径输入分别取证。


## 定位或复核

根因属于 macOS nativeActionFacts 的菜单上下文分类：仅凭 AXMenuBar 角色或祖先，便把窗口内部的菜单也当成全局应用菜单。其 scope 不属于 applicationRoot，原生菜单动作与普通元素鼠标候选因此均被屏蔽。候选以已验证身份中的 observedInteractionSurface 正证识别窗口内菜单；无窗口证据及真正应用菜单继续保持原门槛。身份、窗口／模态、命中与最终派发检查、选路优先级和禁止不确定重放合同均未改变，无应用名称特判。

语义依据：Apple kAXMenuBarAttribute 是应用对象上的菜单栏关系；kAXMenuBarRole 只声明角色。参考 Qt Cocoa 角色映射实现，MenuBar 角色映射本身同样不证明全局应用归属；这份参考源码不宣称就是已安装 Cura 的精确构建版本。


来源 `cua_issues:historical/source-records/cua-dataset/CURA-MENU-01-preferences-element-no-route.md`。

[同月目录](INDEX.md)
