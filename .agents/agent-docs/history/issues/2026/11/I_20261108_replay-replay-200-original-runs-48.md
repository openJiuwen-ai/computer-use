---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-original-runs.md#48"]
---

# D16-053 原题未通过 · Slicer 只应用了 Segment_2、60–180，原数据标量范围为 20–180，实际控件拒绝 255，公开提示也未给精确阈值

200 项回放的历史复盘。按来源文件或批次日期登记。

Slicer 只应用了 Segment_2、60–180，原数据标量范围为 20–180，实际控件拒绝 255，公开提示也未给精确阈值。自有输出目录空，无重载。模型直接读文件并到 Finder Documents 核验

C2 未过 Segment Editor中Segment_1的分割区域对应椭球内部，阈值设置150至255

C3 未过 outputs/segmentation.seg.nrrd存在；在Slicer重新加载后是Segmentation节点，segment数=1，非空且标签二值区域对应volume中强度180。

确认同次新 AX 与旧画面不一致、历史模态拦住当前图像点击。旧模态具体在线状态和像素陈旧来源未定。保存动作确曾发出，但同名文件是否写到 Documents 未独立证明，不能判 SDK 写错路径

来源 `cua_issues:historical/replay-200-original-runs.md#48`。

[同月目录](INDEX.md)
