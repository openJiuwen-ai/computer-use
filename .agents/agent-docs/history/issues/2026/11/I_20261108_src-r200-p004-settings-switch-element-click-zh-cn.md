---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P004-settings-switch-element-click.zh-CN.md"]
---

# R200-P004 · 系统设置开关的元素点击拒绝，图像点可定向执行

原始问题快照 `R200-P004-settings-switch-element-click.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D01-004 正式模型运行，Worker01 0780473。增加对比度控件原节点 AXCheckBox／AXSwitch，已启用，公布 AXPress，原 frame [1014, 220, 36, 16]，值为 0。元素点击的鼠标命中证据只有覆盖整窗的宿主 AXHostingView 祖先，原控件服务实际为 PID 2176、window 298。一次元素点击未发任何输入。随后以同窗图像点 (666, 146) 定位到屏幕 (1023, 230)，仍在原控件范围内。原生向同一进程服务发送一组定向点击，系统立即开启两个目标开关。无全局输入、真实鼠标移动或前台切换。

当前两个合法路线分别处理。原生 AXPress 的普通点击等价性未被证明。下一步用限定的系统级命中查询核对原控件中心与成功坐标能否得到原对象或相同服务归属。只有达到精确证据才完善远程宿主祖先的局部修正，不放宽普通命中或全局输入。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P004-settings-switch-element-click.zh-CN.md`。

[同月目录](INDEX.md)
