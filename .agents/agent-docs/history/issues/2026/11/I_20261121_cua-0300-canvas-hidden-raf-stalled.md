---
topics: ["project-evolution"]
relations:
  related: ["I_20261121_cua-0065-canvas-cold-first-move"]
sources: ["cua_issues:issues/CUA-0300/issue.md"]
---

# [macOS] Canvas 冷隐藏画板在可信首移后仍卡在手柄绘制回调

原问题号 `CUA-0300`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

实际页面已收到可信无键移动并请求 rAF，原手柄仍迟迟不生成


## 原记录的归因与证据

隐藏调度阻止已排队的回调，外部独立窗口流虽有帧也不能推出原页面绘制


## 证据范围

生产路径的同原窗首移、绘制、角点接收和实际缩放各需串接验证 进程外 AX 能作为实测自有夹具的停止条件，单凭相同的拖前纯树仍无法决定何时启动流。


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0300/issue.md`。

[相关 · \[macOS\] 原版 Canvas 全遮挡冷态首移到窗后未进页面](I_20261121_cua-0065-canvas-cold-first-move.md) · [同月目录](INDEX.md)
