---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-pinned-evaluation.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# OSWorld 固定版本评分与字体复测（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

从原始素材重新准备输入，执行前同时核对文件、query.txt 与验收 README 的哈希。本轮没有追加“上方主标题”的澄清。ReAct 自行完成第 3／4／5 页主文本框右对齐／居中／左对齐和保存：57 次工具调用、7 次外层错误、626 秒自然结束。逐项检查了全部调用、回执和 26 张不同截图。

六项产物检查通过：六页保留、非空文字对象能够按文字结构无歧义对应、三个目标的全部段落对齐正确、其他可直接解析的段落对齐保留。按指定版本的原参数，两份 Gold 分别得 1 和 0，原任务的 or 得 1。输出 SHA-256 为 9da82c4fff9d40673c0053b4b13c33ec53e737ade154de16c27ba20b53f1b915。这些检查不等于所有格式逐字保真；保存后的形状尺寸仍有细小量化差异。

## 机制与选择

从已完成第 7 题的结果另复制一份 Default-Font-Probe.xlsx，明确告诉 Agent 已诊断的默认字体变化，让它通过文档的 Default 样式修改 Western / Asian / Complex 字体。93 次调用、3 次外层错误、1095 秒自然结束；逐项检查全部调用和 15 张不同截图。此为有指导的修复诊断，不能计作原任务一次自主通过。

Element.typeText、Tab、鼠标失焦均能输入正确 Arial；保存并 Reload 后，Western 与 Complex 保持 Arial，Asian 栏再次显示苹方-简。独立读取文件发现，实际存储的默认字体已恢复 Arial，主题的 Latin / ea / cs 也均为 Arial。Agent 最后推断“主题被写成苹方”缺少依据，与原始文件不符。能确认的是重新导入后的 UI 差异，尚不能断言具体内部导入原因。

## 验证及边界

本机实际版本为 LibreOffice [网络地址]，构建 bce0998afefdbc355585ca324285661a2170ba77；任务固定提交的官方环境说明要求 [网络地址]。因此此前“与任务来源使用相同 LibreOffice”的条件并不成立，固定任务／Gold／评分器并没有同时固定应用版本。

读取本机版本对应的官方源码：TableLayouter::LayoutTableHeight 先按单元格最小内容高度约束实际布局，再求表格外框；非 bFit 路线不会把布局结果回写到各行的 Height 属性。导出器又分别读取形状 getSize() 写外框、读取每行 Height 写行高。所以“行高属性不变、外框却改变”在实现上并不矛盾；确认尺寸后重新布局也能解释界面输入成功却未保留请求尺寸的现象。这是源码机制与现象相符，不是对该任务某个单元格最小高度的运行期跟踪证明。来源：布局代码、外框与行高导出。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-pinned-evaluation.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `54906ca1b3d44dca`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/osworld-pinned-evaluation.zh-CN.md)

[同月目录](INDEX.md)
