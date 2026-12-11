---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/macos-click-boundaries-20261022.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# [macOS] macOS 点击准备、命中与私有能力修正

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

日期：2026-10-22。基于 main e6a1dcec94ffd29222940621f0a7842d1d725e8a 的已有未提交工作树。此轮只修改 macOS 机制及相关测试／文档，公共 API、协议、Windows／Linux 实现不变。前一轮跨平台结果见点击 Pipeline 验收。

后台窗口准备 · AXActivationPoint 只证明窗口内的一个点，可能是另一个业务控件；额外 move/down/up 可触发它 · 删除 PrepareWindowActivationPass 及窗口激活点／chrome 点算法；只保留通知和窗口属性准备

## 机制与选择

授权前台准备 · makeKeyWindow 内还隐藏 raw type 1/2 鼠标记录 · 删除 raw mouse 配方及 SLPSPostEventRecordTo 绑定；明确命名为窗口选择，保留授权激活、原窗口 raise 和既有最终检查

## 验证及边界

NativeElementHitSelectionTests 覆盖状态保真、中心遮挡、激活点、后台兼容、候选预算、取消、固定点与 scroll 原语义；NativeInputWindowHitTests 覆盖私有查询缺失／错误、公开身份歧义、已知 ID 冲突及成功私有查询不增加 AX；架构检查禁止后台与授权前台窗口准备隐藏鼠标输入。符号缺失使用故障机制测试，没有声称真实替换系统私有符号做过实机验收。

完整命令输出、当前源码清单及驱动摘要保存于 .artifacts/macos-click-boundaries-20261022/。全套 62 个原生测试程序编译执行通过；全量 Python 运行 2,102 项，2,012 项通过、90 项依环境跳过，零失败（111.376 秒，tests-final.log）。公开点击专项 31 项、滚动专项 19 项通过。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/macos-click-boundaries-20261022.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `f966de8def565278`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/archive/acceptance/2026-10/control/macos-click-boundaries-20261022.zh-CN.md)

[同月目录](INDEX.md)
