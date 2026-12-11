---
topics: ["input-routing", "window-observation", "build-runtime", "architecture"]
sources: ["cua-docs:ga-windows-input-permission-implementation.zh-CN.md"]
---

# [Windows] Windows 共享输入授权合同增量（2026-11-02）

研发或验收记录。日期 2026-12-09 采用本次登记日，实际事件日期待考。

原 Windows hello 只接受固定 exclusive 字符串，默认未提供区分窗口激活与全局输入的授权。SDK 的窗口准备、对象操作、全局 SendInput 因此不能独立表达第三档边界。本轮改成会话 globalInputAllowed 严格布尔值，由 SDK 传入、原生确认，隔离 worker 同值传递并核对。删除旧环境变量、模式字段和桌面观察中的 mode，无兼容分支。

现有 UIA 动作／整值替换／ScrollPattern、定向字符消息、焦点准备、原目标与图像映射、原生去重、成对释放均保留。新增的权限判断只属于 SDK 的全局输入路线，不要求所有对象操作持有全局授权。

## 验证及边界

构建与测试记录 保存完整编译命令、源码快照及二进制 SHA256；输出。使用已有 Roslyn／.NET Framework 参考程序集，完整 Windows 驱动源码编译通过；六个 portable mechanism suites 通过。

新增 NativeGlobalInputTests 检查默认未授权、最终注入边界在系统调用前拒绝、不虚报 effect、鼠标／键盘准备入口、无授权不进入 shell 菜单恢复，以及真实 NativeKeyboard 编排中的相邻行为：普通 focus 可准备、未授权 key 不准备、显式授权 key 准备后只派发一次。已有对象替换、显式 action、滚动、坐标链的 portable suites 保持通过。旧 foreground recovery 的已派发／尝试次数测试显式授权，避免被新权限条件提前短路而虚假覆盖。

原件涉及 问题与保留行为、条件归属与次序、状态与旧规则处理、验证与限制。

原件 `cua-docs:ga-windows-input-permission-implementation.zh-CN.md`。 内容摘要 `fb07ae2de07975fb`。

[同月目录](INDEX.md)
