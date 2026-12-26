---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/FIRST10-GLOBAL-01-input-source-menu.md"]
---

# FIRST10-GLOBAL-01：菜单栏输入源点击未确认生效

原始问题快照 `FIRST10-GLOBAL-01-input-source-menu`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

ABC 已成功添加，并在系统设置的输入源列表中确认。任务还要求切换到 ABC，并确认它是当前输入源；卡住的是打开菜单栏输入源菜单这一步。

项目根据桌面截图执行一次 computer.click(at=(764, 9))，回执为 dispatched。后续观察没有确认菜单打开，当前输入源也未得到验证。测试后已恢复原输入源列表；原先正在使用的输入源没有可靠基线。


## 定位或复核

复核既有记录没有找到后续菜单／ABC 当前勾选实测，故在 worker02 的单屏 1440×900、macOS26.5.2/25F84、SDK0b3212／signed084ac 上独立验证。基线为 ABC 唯一键盘源且 current/selected=ABC，Show Input menu=false；正常设置显示图标后，新鲜桌面图选择 (1205,15)，一次原 Computer.click 首次打开菜单。最终 Quartz 点均为该点，实际 HID [5,5,1,2]，dispatch/cleanup完整；菜单窗口及加载后内容可见，无入口重放。

因为单源菜单不显示 ABC 选择行，正常设置临时加入 U.S.，再经正常菜单切到 U.S. 并确认。一次新入口点击打开带 U.S. 勾选的菜单，一次 Computer (1235,48) 选择 ABC；系统 QUERY current=ABC/selected=true，重新打开菜单的实图显示 ABC 勾选。随后正常移除临时 U.S.、关闭菜单开关、恢复 General 导航并 Close 设置；current/enabledSources 与记录基线逐字段相等，MCP退出、旧文稿未写。未改生产代码。


来源 `cua_issues:historical/source-records/cua-dataset/FIRST10-GLOBAL-01-input-source-menu.md`。

[同月目录](INDEX.md)
