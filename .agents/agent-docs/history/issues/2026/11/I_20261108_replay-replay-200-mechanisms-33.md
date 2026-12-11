---
topics: ["input-routing", "agent-integration"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#33"]
---

# 系统设置远程宿主开关点击命中与图像点路线

200 项回放的历史复盘。按来源文件或批次日期登记。

元素点击被拒，图像坐标可定向改变开关。

D01-004 正式模型运行，Worker01 0780473。增加对比度控件原节点 AXCheckBox／AXSwitch，已启用，公布 AXPress，原 frame [1014, 220, 36, 16]，值为 0。元素点击的鼠标命中证据只有覆盖整窗的宿主 AXHostingView 祖先，原控件服务实际为 PID 2176、window 298。一次元素点击未发任何输入。随后以同窗图像点 (666, 146) 定位到屏幕 (1023, 230)，仍在原控件范围内。原生向同一进程服务发送一组定向点击，系统立即开启两个目标开关。

保留普通命中约束，独立核对原控件中心系统命中和 AXPress 等价性。

来源 `cua_issues:historical/replay-200-mechanisms.md#33`。

[同月目录](INDEX.md)
