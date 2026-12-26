---
topics: ["action-receipts"]
sources: ["cua-programmatic-toolkit:docs/research/control/write-dispatch-oss-2026-10-23.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# pywinauto、Hammerspoon、Peekaboo 写入派发源码复核

研发或验收记录。日期 2026-10-23 采用来源文件或批次日期。

返回跨项目对照与优化建议

研究日期：2026-10-23。只读源码与官方文档；没有运行外部程序、安装依赖或改变桌面。结论是静态机制对照，未将潜在缺口写成已复现产品故障。

## 机制与选择

send_chars：parse 后 SendMessage WM_CHAR；不走真实键盘 down/up。

send_keystrokes：先给目标 WM_ACTIVATE(WA_ACTIVE)，AttachThreadInput，保存键状态，PostMessage WM_KEYDOWN/WM_SYSKEYDOWN/UP，按键状态栈 SetKeyboardState，每端等 10ms。源码明确提示应用兼容有限、组合键可能失效。这里所谓“inactive”仍会发激活消息并改变关联队列键状态，不是纯无副作用背景准备。

## 验证及边界

没有在本机（Windows）动态执行macOS业务场景，没有运行第三方库，没有测试其release打包或所有分支；源码中的应用兼容注释保留为上游解释，不冒充我们的实测结论。Apple当前部分页面仅有符号签名；上文私有SkyLight记录/路由字段及历史PSN使用均按实际源码证据描述，未宣称Apple支持合同。

原件 `cua-programmatic-toolkit:docs/research/control/write-dispatch-oss-2026-10-23.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `c8358ef1da37ca2d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/research/control/write-dispatch-oss-2026-10-23.zh-CN.md)

[同月目录](INDEX.md)
