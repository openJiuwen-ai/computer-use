---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/tool-output-rendering.zh-CN.md", "document-revision:da4978b337f859903edeab8882507478aaa8cd18"]
---

# 工具返回展示

研发或验收记录。日期 2026-09-28 采用Git 提交日期。

目标：在保留操作对象、独有内容、状态、关系和未知信息的前提下，使模型能直接理解当前界面和每次操作的结果。展示层读取原始观察和回执，不选择输入策略、不重放动作、不修改原生对象。

上例是格式说明；真实树使用 tab 缩进。Observation 是后端此次采集的原有标识，不增加原生协议字段，也不宣称树与截图原子同步。Document 的已知 URI 和 unknown 均保留。多窗口目录及关系继续报告当前窗口、模态归属、阻塞和未知关系；菜单报告仅省略已在窗口头部或目录出现的标题，不能根据主窗口或焦点报告推断菜单一定执行在该窗口。

## 验证及边界

代码检查通过，主项目 372 项、ReAct demo 104 项、经验示例 28 项测试通过，共 504 项。新增回归覆盖：同一回执对象去重但复制对象正常打印、动作派发次数与目标不变、旧文本快照与新观察区分、长字符串不被 Node 的默认打印限制静默截断、菜单选中与内容选中分开、摘要保留焦点冲突，以及压缩图片说明不授予坐标操作权限。

只读取得六个已运行应用的界面，使用同一份原始观察分别通过提交 f20cc17 的旧渲染器和新渲染器生成文本。逐项核对差异，原始对象、可见元素引用、操作绑定、关系引用和覆盖范围均保持一致。另对照系统设置与文本编辑截图，确认摘要可以对应界面中的搜索框、文本区和选中内容。

原件涉及 动作回执、文本快照与图片、验收边界、2026-09-28 验收。

原件 `cua-programmatic-toolkit:docs/tool-output-rendering.zh-CN.md`。 版本 `da4978b337f859903edeab8882507478aaa8cd18`。 内容摘要 `1e1601431b2aed9f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/da4978b337f859903edeab8882507478aaa8cd18/docs/tool-output-rendering.zh-CN.md)

[同月目录](INDEX.md)
