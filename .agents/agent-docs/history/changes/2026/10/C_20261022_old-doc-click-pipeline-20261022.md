---
topics: ["input-routing", "verification", "architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/click-pipeline-20261022.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 点击 Pipeline 实施与验收

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

日期：2026-10-22。状态：三端实现、自动回归和代表性实机验收完成；腾讯会议前台 HID 已打开预定表单，窗口定向点击仍未打开。对应设计与协议。源码基于 main e6a1dcec94ffd29222940621f0a7842d1d725e8a 的已有未提交工作树；本次没有将既有修改回退、提交或发布。

公共端将 click 的候选选择与准备拆开：按原意图、路线局部 admission、HostPolicy 和稳定历史选择一个 offer；通过既有 NativeUnitScope 发出一次 execute。原生在自己的线程及资源范围内执行准备、重新取原目标点位、最终守卫、单一 delivery 派发和配对释放。其他意图及未协商驱动保留旧流程。

## 验证及边界

实际模块均为 [本机路径]，由 main 上当前未提交源码启动独立 SDK，未更新插件。最终驱动重新构建并签名，SHA-256 为 1a8bf135786ca3e6aa6df6aff962cbcc5ee903830d3392fd9da3edb64a36071c。源码清单、每条写入、鼠标计数、前后树与截图均保存在各夹具报告中。

exclusive，9 项通过 · 原行单选、零几何、多选替换、已选行真实点击、空集合直接选择、非空集合不追加选择、无效果写入不重放、行内按钮、双击 · .artifacts/ax-selection-20261022/1792674283785400000/

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/click-pipeline-20261022.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `9b1466f0ec494a4a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/archive/acceptance/2026-10/control/click-pipeline-20261022.zh-CN.md)

[同月目录](INDEX.md)
