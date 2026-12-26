---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/ga-codex-differential-fixes-20261023.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# Codex 差异问题的根因与修复验收

研发或验收记录。日期 2026-10-23 采用来源标明的日期。

2026-10-23，承接原子操作复核与配对补测。用户已将阶段从“只记录”改为定位并修复。A 独立验证，B 定位和实施，协调者审查源代码、旧执行记录及必要的 Codex 逆向证据。同一桌面串行交接，腾讯会议 CUA-0026 继续按用户要求跳过。

## 机制与选择

旧实现先按元素发布时的父 surface 计算阻挡，再验证原元素当前所属窗口。父 Open 树继续读取 Go To sheet 得到的真实字段，因仍带父 surface，被自己所在的模态挡在正文派发之前。显式读取模态 Window 可以输入，但只是额外的观察恢复。

## 验证及边界

B 在两份全新冷 AppKit 文档中确认唯一内容 down 与准确后续插入，保护前缀及另一文档均不变；另一臂请求前实际同 App 的另一窗口为 key、assist=0，目标内容 down 成功。case 名不作为初态证明，原件 generic-first-mouse-summary.json 分开保留观察过期、测试发现过滤错误、主动取消和实际初态变化，没有合并成全部矩阵通过。

A 的首个真实冷豆包 P308 则未通过。原按钮 P305 AXPress 展开没有准备副作用；新截图的唯一 (309,28) 请求选中 macos.hid.v1、foreground=true，但原生 execute125 在760.65ms后报告 could not establish application activation before window preparation。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/ga-codex-differential-fixes-20261023.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `c1749a23ddb187c3`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/archive/acceptance/2026-10/control/ga-codex-differential-fixes-20261023.zh-CN.md)

[同月目录](INDEX.md)
