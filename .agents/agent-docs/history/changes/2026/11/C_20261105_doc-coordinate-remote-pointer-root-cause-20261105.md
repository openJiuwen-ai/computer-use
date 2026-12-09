---
topics: ["input-routing"]
relations:
  related: ["I_20261105_cua-0070-coordinate-host-vs-content-receiver", "I_20261105_cua-0073-coordinate-preparation-stale-recipient"]
sources: ["cua-docs:coordinate-remote-pointer-root-cause-20261105.zh-CN.md"]
---

# 坐标定向点击与应用键盘输入的接收端缺口

研发或验收记录。日期 2026-11-05 采用来源标明的日期。

这次失败是 SDK 的坐标鼠标路线没有解析到实际事件接收端：它把事件投给展示文件面板的宿主进程，搜索框实际由 Open and Save Panel Service 接收事件。随后应用／窗口键盘路线正确解析到了该服务，但焦点仍在文件列表，因此字符被列表接受。

“定向鼠标点击一个位置，再向该应用输入文字”是应当支持的基础操作链，不能让模型为系统的进程分工换用另一套调用方法。已有元素鼠标路线能够到达正确接收端，应补齐坐标路线与它之间的能力缺口。

## 验证及边界

前面的候选逻辑确认了原窗口和坐标可操作，后面才解析实际接收端；粗命中被多次查询，但始终没有获得所缺事实。公共回执如实叫 dispatched，本轮不是把确认结果写成 verified 的错误。然而，从调用方体验看，一次完整点击仍然落空，SDK 没有在派发前解决这个可解决的机制缺口。

优先工作应是派发前落实正确 endpoint。不能先向宿主发一遍，再因没有观察到焦点变化而对服务补点：对按钮等目标可能造成重复效果。也不能给所有点击加“必须改变焦点”的成功标准，很多正常点击本就不改变键盘焦点。

原件涉及 已确认的结论、实机对照及证据范围、失败的具体调用流程、坐标鼠标路线、为什么元素点击成功、为什么后面的应用输入没有补救。

原件 `cua-docs:coordinate-remote-pointer-root-cause-20261105.zh-CN.md`。 内容摘要 `091c128decb710f2`。

[相关 · 坐标入口把宿主命中当内容接收者](../../../issues/2026/11/I_20261105_cua-0070-coordinate-host-vs-content-receiver.md) · [相关 · 置前后的定向接收证据没有更新](../../../issues/2026/11/I_20261105_cua-0073-coordinate-preparation-stale-recipient.md) · [同月目录](INDEX.md)
