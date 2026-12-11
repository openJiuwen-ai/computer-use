---
topics: ["window-observation"]
relations:
  follows: ["I_20261019_cua-0020"]
sources: ["cua_issues:windows/issues/CUA-0020/diagnosis.md"]
---

# [Windows] 腾讯会议常规设置的复用行偶发缺少复选框节点 · 定位

CUA-0020 的定位。编目日期 2026-10-19 采用来源标明的日期。

候选 C16g 未改生产实现。视频页返回常规设置后，麦克风复用行出现可见控件而无节点的现场。先保存已捕获原始图、原始树，再独立查询同一 HWND／PID 与行矩形；三轮 Raw／Control／Content、FindAll、缓存子项都为空，点位只命中行。正式 Codex 也漏同一子项。这里当前 UIA 暴露边界已确认，不能归因为公共 Python 把已有麦克风节点过滤掉。

缺失状态持续经过三轮源码视觉 ON→OFF 和一轮正式 Codex ON→OFF，实际图像变化、UIA 仍缺项，最终 off。三个没有 UIA 子控件的原生绘制夹具在新应用／驱动环境均通过，无关输入框不变。接受该可见页面的视觉路线，详见 验收和 C17 原始证据。

Qt 内部触发未知，GetIAccessible null 不是损坏证据，未穷尽其他原生技术。C13 摄像头原缺失没有同现场直接 COM 对照，因此总体根因可信度保留 likely；接受限制不计作机制修复，不据新正常状态倒推旧状态。

来源 `cua_issues:windows/issues/CUA-0020/diagnosis.md`。

[原记录 · \[Windows\] 腾讯会议常规设置的复用行偶发缺少复选框节点](I_20261019_cua-0020.md) · [同月目录](INDEX.md)
