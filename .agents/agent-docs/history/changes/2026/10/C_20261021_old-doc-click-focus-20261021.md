---
topics: ["input-routing", "foreground", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/click-focus-20261021.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# [macOS] macOS 点击与焦点：2026-10-21 实施验收

研发或验收记录。日期 2026-10-21 采用来源文件或批次日期。

实现 v6 点击与焦点方案的后台鼠标与共用准备首版。模型 API、读树／压缩、元素绑定、Windows／Linux 不因本次修改改变；没有新增应用名称分支，没有自动恢复旧前台。

起点 commit：e6a1dcec94ffd29222940621f0a7842d1d725e8a。测试主机 macOS 26.6.1，build 25G76，Apple Silicon。使用当前源码独立 SDK／原生进程，不依赖已装插件旧进程；驱动由 uv run computer-use-build 构建并签名。源文件、驱动哈希及环境保存在 .artifacts/click-focus-20261021/source-manifest.json。工作树另有并行进行的 Python 读取／类型变更；本轮生产修改集中在 macOS 控制与 Skill 说明。

## 机制与选择

后台按钮统一拒绝。 旧 NativePointerReadiness 只给 wheel 开放后台路线，click／drag 在准备之前被否决。现改为确认窗口定向传输及准备回执后允许一次请求手势；AX 主动作仍优先，前台实际命中时保持 HID。

把键盘焦点当成鼠标投递门槛。 旧路线还要求标准前台文档的 AXFocusedWindow 相等，并在鼠标检查中反复读取角色／子角色。现删除这些派发门槛及焦点查询；身份、原生窗口、图像坐标、已知模态、实际 HID 命中及独立同窗口控件冲突仍由现有原生边界处理。键盘接收者确认保留。

## 验证及边界

tests/fixtures/SyntheticFocusProbe.swift 是普通 AppKit 应用，使用两个重叠标准窗口、拒绝 first mouse 的自绘控件、两个输入框、原生按钮及不允许成为 key 的子面板。真实 NSApplication.sendEvent、控件回调、active/keyWindow、输入值、系统前台、鼠标位置独立记录；SDK 回执不是成功依据。

通过记录：.artifacts/click-focus-acceptance/1792582056055817000/，report.json: passed=true；较早的重复验证另见相邻目录。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/click-focus-20261021.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `d923fac1ff98c47f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/archive/acceptance/2026-10/control/click-focus-20261021.zh-CN.md)

[同月目录](INDEX.md)
