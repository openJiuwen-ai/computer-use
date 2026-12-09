---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-additional-input-apps-20261028.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# [Windows] Windows 新增本机应用写入验收（2026-10-28）

研发或验收记录。日期 2026-10-28 采用来源文件或批次日期。

> 2026-10-28 本批最新导航：当前 source912／native183，Windows 默认 driver 1b919e675a0b556b…；最新有限结果见Calculator 五意图与三端有限对应。

> 下文旧 8d6ed… 及各历史“当前”段落按原截点保留；本批有限验收不宣布整体 Windows GA。

## 机制与选择

当前工作树main的公共Window guard修复（pipeline3745488c…／source912／Windows生产183／默认driver8d6ed）已完成三个fresh SDK原Explorer正式Escape样本：1.063／1.047／1.516秒。三轮均保存明确Window、contextNone、0Window.read，actual刷新wire与retained目录一致，choices3／focusedNone／anchor旧歧义谓词为真；唯一key_sequence派发到原Window，Root实际后图确认菜单关闭／Aselected／同ownfolder。

前两轮为Root外部Sky一次右键setup；第三轮预先说明等价安排，直接用本轮Toolkit App图授予A点(400,254)，唯一App.click(right,1)1.079秒，SendInput3/3；pointer内部有foreground activation准备，只有额外prepare RPC为0。首Desktop帧Root实际不见菜单，第二帧实际见菜单，之间0额外输入/0重放，原因仍unknown；一Window Escape后本轮Desktop终图确认closed。此正常截图右键setup不改本卡visual_fallback=unverified。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-additional-input-apps-20261028.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `cb97e8bdfac6de4a`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/archive/acceptance/2026-10/control/windows-additional-input-apps-20261028.zh-CN.md)

[同月目录](INDEX.md)
