---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/tool-output-rendering.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 工具返回展示

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

目标：在保留操作对象、独有内容、状态、关系和未知信息的前提下，使模型能直接理解当前界面和每次操作的结果。展示层读取原始观察和回执，不选择输入策略、不重放动作、不修改原生对象。

## 验证及边界

代码检查通过，主项目 372 项、ReAct demo 104 项、经验示例 28 项测试通过，共 504 项。新增回归覆盖：同一回执对象去重但复制对象正常打印、动作派发次数与目标不变、旧文本快照与新观察区分、长字符串不被 Node 的默认打印限制静默截断、菜单选中与内容选中分开、摘要保留焦点冲突，以及压缩图片说明不授予坐标操作权限。

只读取得六个已运行应用的界面，使用同一份原始观察分别通过提交 f20cc17 的旧渲染器和新渲染器生成文本。逐项核对差异，原始对象、可见元素引用、操作绑定、关系引用和覆盖范围均保持一致。另对照系统设置与文本编辑截图，确认摘要可以对应界面中的搜索框、文本区和选中内容。

原件涉及 动作回执、文本快照与图片、验收边界、2026-09-28 验收。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/tool-output-rendering.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `eb893dbab0018408`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/tool-output-rendering.zh-CN.md)

[同月目录](INDEX.md)
