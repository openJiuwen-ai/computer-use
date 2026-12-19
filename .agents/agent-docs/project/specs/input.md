# 目标、输入与恢复

一次写入固定操作意图和原目标。共用层负责解析、可用路线和进度，原生机制负责最终检查与动作。权限拒绝、原对象失效或系统取消应保留实际原因。有界恢复沿用调用预算和已产生的效果。[目标解析](../../../../computer_use_engine/interaction/write/resolution/) · [路线选择与执行](../../../../computer_use_engine/interaction/write/routes/)

| 发生的事实 | 本次调用怎样继续 |
| --- | --- |
| 准备前缺少当前焦点、几何或指针证据 | 由需要该证据的机制按需准备并在使用前更新。未受影响的对象动作继续参与选择。 |
| 原控件仍有效，但一次几何查询命中遮挡它的同应用窗口 | 判定这次命中的作用范围。用同位置的原始接收者和相邻控件区分遮挡、替换及真正的错目标。[覆盖窗机制](../../../../os_adapter/macos/Sources/Control/Click/NativeCoveredWindowClick.swift) |
| 点击、文字输入或命令已经可能派发 | 回报已有进度，处理必须配对的释放或清理。依据原路线的事实决定能否续行，防止同一业务输入产生两次效果。[恢复判断](../../../../computer_use_engine/interaction/write/passes/write_replan_gate.py) |
| 需要显式全局点击 | macOS 的应用截图点先按原应用窗口准备，再依据当前位置换算。桌面截图点直接按桌面位置派发。键盘按系统当前焦点派发。[全局输入](../../../../computer_use_engine/interaction/global_input.py) |

典型正反对照为原表格仍可收件时一次点击成功、原表格已移除时相邻表格收到零次。实机输入同时检查实际目标、原窗口和用户前台；端口模拟可验证选路与不重放的合同。[定向点击实机夹具](../../../../tests/manual/macos_element_click_geometry.py) · [Windows 输入合同](../../../../tests/native/windows/IntentTests.cs) · [返回契约目录](INDEX.md)
