---
topics: ["input-routing", "architecture"]
sources: ["cua-programmatic-toolkit:docs/research/control/click-pipeline-linux-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# [Linux] Linux 点击派发：调研与 Pipeline 设计依据

设计或调查。日期 2026-10-22 采用来源标明的日期。

Linux 应共享“意图、范围、预算、策略选择、派发进度、结果”合同，但不能拥有一个笼统的“Linux 鼠标事件通道”。现有可靠基线是 AT-SPI 定向动作与 X11 全局 XTest 指针序列，Wayland 原生无障碍子集独立可用。X11 MPX、Wayland portal/libei 和 compositor 扩展各自有设备、授权、坐标和生命周期前提，应成为独立策略，不得在 helper 内隐式换路。

必须保留当前 v5 的既有行为：shared 可对未遮挡的后台窗口进行 XTest 点击，不要求先激活窗口，也不要求键盘焦点。 这条路线会移动真实指针；“后台窗口”“不主动激活”“不移动用户指针”是三个不同事实。重新设计不能把 shared 改成一律拒绝全局指针，也不能将此路线描述成隔离的后台地址投递。

## 机制与选择

以下链接均指向 cd134c2，上游注释中的成功陈述不自动构成本项目验收。

## 验证及边界

先保留现有有价值的机制回归：动作重排/同名动作、false-after-effect、关闭窗口、图像无 AX、元素/坐标几何差别、1px 可用区域、hover 改变目标、双击第二次 press 检查、丢失 press 回复、release 失败、取消、popup 和模态。来源：Action 测试、Pointer 测试、Element Pointer 测试、XTest 事件测试。

迁移验收至少包含下列完整链，使用 GTK/Qt 最小 fixture 的进程内事件和控件回调作独立 oracle；记录 exact 源码/模块/driver 版本，不只判断 SDK 没报错：

原件 `cua-programmatic-toolkit:docs/research/control/click-pipeline-linux-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `9e66bd02fb9e9256`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/click-pipeline-linux-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
