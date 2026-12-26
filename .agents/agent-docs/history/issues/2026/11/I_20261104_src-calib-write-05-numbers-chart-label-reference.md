---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-WRITE-05-numbers-chart-label-reference.md"]
---

# CALIB-WRITE-05 Numbers 图表类别引用的元素点击失败

原始问题快照 `CALIB-WRITE-05-numbers-chart-label-reference`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

原目标确是类别引用正文而非静态标题，无派发来自pointerHit为另一对象；当前等义Element首效绿，未定位到覆盖原旧状态的具体机制。


## 定位或复核

状态：当前等义合法初态的原Element单击已首次生效（无新补丁）；历史hit关系及原任务业务范围独立保留。D07-021 类别标签引用 text 元素 click 返回无可用投递、无派发；截图坐标点击打开编辑器，输入引用成功。图表还残留表头 Month 类别及两个未命名序列，精确三月点值未单独确认，任务部分完成。日志 runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-59060.jsonl。

2026-10-28 离线复核：transport id34／execution33 选的是909 text U+FFFC（子图像910，help“点按表格单元格或键入以添加类别标签”），不是908“标签引用：”。原生target=30fqfo1how4r0:t948 AXStaticText，inspection1393 的 pointerHit=30fqfo1how4r0:t958。只有AXShowMenu语义动作，被普通click排除；pointer两路线均insufficientEvidence，selected=null，无execute／无派发。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-WRITE-05-numbers-chart-label-reference.md`。

[同月目录](INDEX.md)
