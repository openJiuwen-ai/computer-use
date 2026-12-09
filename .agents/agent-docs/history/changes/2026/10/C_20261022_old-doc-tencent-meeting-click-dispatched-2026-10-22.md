---
topics: ["action-receipts", "input-routing"]
sources: ["cua-programmatic-toolkit:docs/research/control/tencent-meeting-click-dispatched-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 腾讯会议：点击已派发但首页无反应

研发或验收记录。日期 2026-10-22 采用来源标明的日期。

本轮可重复的失败已定位到后台窗口定向鼠标路线与应用实际处理点击之间。点击没有被 SDK 校验拦截；目标 PID 的只读事件监听观察到正确窗口上的完整 move/down/up。相同进程、相同窗口、相同坐标改由用户置于前台后，当前驱动的普通鼠标路线立即打开预定表单。

“之前可以打开”的历史记录走了前台准备再派发。当前实现允许合成后台准备，并依据通知／窗口传输记录选择后台路线；准备成功后不会进入前台辅助。两次任务所用的实际路线不同。

## 机制与选择

首页入口的 AX 标识包含 NXQtViewRoot；它使用腾讯会议自定义视图。对实际安装的 wemeet_framework arm64 做离线符号及反汇编检查，恢复了以下关键分支：

NXQtViewRoot::HandlePointerEvent，0x2e34cc · 判断对象、事件及所属窗口后处理指针

## 验证及边界

本地目录：.artifacts/tencent-click-rootcause-20261022/。

result.json：应用／SDK／驱动版本、源码摘要、一次点击合同、事件及证据摘要。

原件 `cua-programmatic-toolkit:docs/research/control/tencent-meeting-click-dispatched-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `52ee70ed73511225`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/tencent-meeting-click-dispatched-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
