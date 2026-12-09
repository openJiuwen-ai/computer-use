---
topics: ["input-routing", "foreground", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/background-input-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 后台输入与 WPS 选区回归

研发或验收记录。日期 2026-09-15 采用来源标明的日期。

后端部署在虚拟机的独立测试目录中，没有覆盖原有部署。test:desktop 的 12 项检查和 test:pointer 的 11 项检查均通过，包括首次点击、右/中键、双击、Unicode、Command+A、B2:B6、窗口移动、同应用遮挡、引用生命周期、预览与退出清理。AppKit 测试窗口以正常事件分派记录鼠标和键盘，未通过改写 acceptsFirstMouse 放宽测试。

仅发送应用内活动通知时，AppKit 的 keyWindow 仍为空；第一次点击被用来建立窗口焦点，画布收不到该次按下。NSEvent 桥接、独立 make-key 记录均未解决。

## 机制与选择

日期：2026-09-16（北京时间）。模型仍为已有配置中的 GLM-5.3-Flash / high，不向模型提供完成任务的脚本。

2026-09-15T15-52-49.474Z-osworld004-vm-2LUCVu：两次只读调用后，模型服务返回 HTTP 502。尚未打开表格，不能计作业务成功。3316 次监测采样未发现目标激活、遮挡或鼠标/修饰键/剪贴板变化。

## 验证及边界

将本机已安装且签名验证通过的 WPS 12.1.28496 应用包复制到虚拟机的用户 Applications，未复制账户或偏好数据。即使通过 activates=false 请求后台启动，首次许可页面仍自行成为系统前台，shared 输入随后被拒绝。这个过程不是后台验收成功。

虚拟机的初始化准备与正式选区测试分别记录。首次许可页面还会使用浮动窗口层级；仅监测 NSWorkspace 前台进程不足以证明没有遮挡，需同时检查窗口层级与顺序。原始记录在虚拟机测试目录的 .artifacts/wps-first-start/ 和 .artifacts/wps-initialization/。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/background-input-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `ba93f84f8eda6cfd`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/background-input-acceptance.zh-CN.md)

[同月目录](INDEX.md)
