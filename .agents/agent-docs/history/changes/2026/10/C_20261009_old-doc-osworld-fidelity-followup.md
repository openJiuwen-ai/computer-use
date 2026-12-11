---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-fidelity-followup.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# OSWorld 输入可靠性与保存保真复核（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

原始 ZIP 关系文件证实：源文件与 Gold 的 slide1 → layout1 → master1，从 master 继承 FFFFFF；先前输出的 slide1 → layout5 → master1，从 layout5 继承同一 FFFFFF。后者的 master 没有显式背景，并非存储了 noFill。此前诊断访问 python-pptx 的 .background.fill，导致它在内存对象中添加缺省 noFill，再把该内存状态误当成文件内容。python-pptx 官方说明明确记录了读取该属性的副作用及 slide → layout → master 继承顺序。原始文件未被诊断写回。

OSWorld 的原函数从 slide 直接跳到 master，漏掉 layout，因此原评分仍为 0。应记录为这个背景比较的基准局限，不能称界面把白色背景弄丢，也不能推断其他比较项均通过。此前第 8 题保存后的表格外框高度差仍独立保留。

## 机制与选择

无效输入轮次的第 20 次调用把 B13 的值解析为 Secondary (partial: time limit; total unknown)，A16 的空值也带上了截断说明。原始值没有这些文字，是旧展示将完整性说明附在 Value 尾部，引入了边界歧义。

值、原生节点、操作绑定均不改；截断原因、数量和继续探查入口全部保留。diff 保留未变节点的局部截断提示，兼容此前的行尾格式。53 项展示、投递与 diff 测试通过，Skill 校验通过。提交 2282ceb。这不保证任意自行编写的正则正确，也未解决原生采集吞吐：第 7 题仍花了大量时间分批读取和重复确认。

## 验证及边界

本机 LibreOffice 为 [网络地址]。对应源码中，默认样式导出用 GetDefApiScript() 选择字体，空白文本的默认文字体系取自应用语言；导入按字体字形支持分别设置 Latin / Asian / Complex 字体。这提供了本机默认中文字体参与往返的可能机制，尚未通过切换同一文档样式的对照证实，不能仅按系统语言断言根因。本机配置中 UI 的 ooLocale 为 en-US，也不足以证明上述默认文字体系是什么。

来源：默认样式导出、空白文本的默认文字体系、字体导入。没有为 LibreOffice 增加后端特判、改写业务 XML 或放宽评分参数。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-fidelity-followup.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `e19eb24176149b30`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/osworld-fidelity-followup.zh-CN.md)

[同月目录](INDEX.md)
