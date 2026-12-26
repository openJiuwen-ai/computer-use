---
topics: ["foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/guard-fixes-20261027.zh-CN.md", "document-revision:f17631d686e626a45e4ddf7376b171cd96e32e39"]
---

# 后台误拦截修复与时间列表日期约束对照

研发或验收记录。日期 2026-10-27 采用来源标明的日期。

后台鼠标路线不应因应用不在系统前台就统一拒绝。默认实现现在允许通过原窗口准备的单次 click／drag／wheel；对象身份、范围、坐标、模态及派发边界继续验证。

控件声明的 AXRaise 可能承担局部聚焦。已知控件同时声明该动作且 AXFocused 可写时允许后台调用；应用、窗口、菜单和未知角色保持原边界。没有取消键盘接收者检查。

## 机制与选择

日期：2026-10-27。延续独立放宽实验，修复已证实的两类误拦截，并区分腾讯会议时间项的输入派发与应用实际接受。

最初的“路线不可用”来自我们的全局前台守卫，已修复。去掉该守卫后，“列表关闭、值未变”需要观察实际选项是否可用，而不能再次等同于事件没有送达。

## 验证及边界

矩阵覆盖准备与未准备、shared／exclusive、前后台、身份冲突、控件／窗口／菜单／未知角色、focus 是否可写及其他动作不受影响。原生目录架构检查、键盘边界合同检查同时通过。正式驱动已从当前源码重新构建，实际验收进程加载摘要见上文。

本地证据目录：.artifacts/guard-fixes-20261027/。steps.jsonl 保存操作前后前台、鼠标、结果与耗时，diagnostics.jsonl 保存选路／准备／派发证据，read-N/ 保存完整文本、截图、原始事实和引用映射。results.json 汇总构建、控制源码差异、复验与清理。报告保留实际边界，不用回执成功代替应用效果。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/guard-fixes-20261027.zh-CN.md`。 版本 `f17631d686e626a45e4ddf7376b171cd96e32e39`。 内容摘要 `e72fb0f4c6509561`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/f17631d686e626a45e4ddf7376b171cd96e32e39/docs/archive/acceptance/2026-10/control/guard-fixes-20261027.zh-CN.md)

[同月目录](INDEX.md)
