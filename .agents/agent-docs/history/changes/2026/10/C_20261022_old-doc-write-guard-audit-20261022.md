---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/write-guard-audit-20261022.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 写入校验审计与修正（2026-10-22）

研发或验收记录。日期 2026-10-22 采用来源文件或批次日期。

本轮检查公共入口、统一 write Pipeline、原生协议、macOS／Windows／Linux 控制单元，以及它们使用的对象、窗口、截图和运行资源边界。结论是：误阻挡主要来自把另一条路线的证据当作整次写入的前提，以及把结果观察当作派发条件。修改按路线收窄依赖，保留最终身份、范围、模式和防重放检查。

这是行为修改。工作树已有大量其他修改，本轮起始源码单独保存，未用 HEAD 差异冒充本轮改动，未提交或推送。

## 机制与选择

原生对象动作 · NativeActionUnit 的已声明动作、目标、启用与菜单上下文 · Object/Pipeline 的真实 UIA 对象、Role、Enabled、唯一 pattern；Prepare 后再核验 · action/pipeline 的 Action 名称／必要描述、索引、启用与范围 · 保留动作必需条件；标签、几何、键盘焦点不成为统一门槛

独立文本对象 · NativeTextUnit 的专门 TextValueContract：限定角色、可写值、明确不依赖焦点／选中文本 · ValuePattern、IsReadOnly、Enabled 与真实对象；派发前再次取得 pattern · EditableText、EDITABLE、非 READ_ONLY、真实对象；插入另需有效选区／编码 · 保留。A 去除公共层附加树要求；C 隔离 Windows 可选值观察

## 验证及边界

修复前定向回归 · 公共强制查询与 Windows 附带键盘失败复现；Linux 原始 provider 失败另行复现 · before-tests.log、linux-before-tests.log

第一组定向回归 · 133 项通过；包含编辑器发现、公共 Gate、未知派发不重放及生产 Windows 文本管线 · targeted-tests.log

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/write-guard-audit-20261022.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `35073a8cbb5ad8f8`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/archive/acceptance/2026-10/control/write-guard-audit-20261022.zh-CN.md)

[同月目录](INDEX.md)
