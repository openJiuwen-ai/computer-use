---
topics: ["agent-integration"]
sources: ["cua-docs:decisions/browser-computer-use-parallelism-survey-20261126.md"]
---

# Browser Use 与 Computer Use 项目怎样用 Decisions 缩短执行时间

设计或调查。日期 2026-11-26 采用来源标明的日期。

macOS Finder，九个文件归入三个文件夹 · 逐个移动 22.693 秒，成组移动 7.387 秒。Jev 请求 10→2，拖动 9→3，固定等待 10.8→3.6 秒。两边均核对了 9/9 文件的去向和 SHA-256。录屏及计时 · 一次给九个文件分类，三组移动依次执行，再判定完成。收益同时来自模型、原生动作和等待；样本为两条演示轨迹。

Google Flights，jev-ultrafast · 三对交替运行均通过。中位用时 9.450→7.092 秒，Jev 请求 22→17，中位浏览器协议调用 1092→101。对照与计时边界 · 两组使用相同模型。同时改了快照、局部目标复核和下拉就绪等待。该 25% 属于整套改动。

## 机制与选择

2026-11-26。筛查 16 个公开仓库，重点核对下列 11 个实现的源码或作者发布的基准。覆盖浏览器表单、真实网页、macOS Finder 和跨应用桌面任务。Luna 样本中有项目直接调用 OpenAI /v1/decisions，Jev 样本既有直连 TypeSafe /v1/systemone 也有经过网关的实现。文中的耗时来自各作者的记录，本次调研没有重新运行云端基准。双后端的实际路由

从一份当前观察里选出几项确定的修改，然后按顺序兑现。 可以按已知输入出题，例如“subject 对应哪个控件、date 对应哪个控件”；也可以按当前控件出题，例如“自动云录制应设为什么状态，还是跳过”。前者对少量明确的委托参数更经济，后者适合单选和复选设置。两者都能延续候选 ID 协议，避免要求模型生成任意长动作脚本。TypeSafe 的实现对每个相关字段提供独立菜单和 SKIP，首个选中动作若是普通点击、滚动或等待就只执行该动作。tontoko 的实现则按输入绑定目标，仅对撞到同一控件的输入重问。TypeSafe 组题和解码 · tontoko 表单执行

原件 `cua-docs:decisions/browser-computer-use-parallelism-survey-20261126.md`。 内容摘要 `733561e6dd5afbec`。

[同月目录](INDEX.md)
