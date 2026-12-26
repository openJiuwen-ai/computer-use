---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-text-context-2026-10-16.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# [Windows] Windows 正文位置与阅读语义：实现与验收

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

2026-10-16。本轮继续讲述人读取对齐方案第二阶段 D／E／F，承接正文来源与阅读组织。实现集中在既有 C#／原生 COM UIA 读取及 Python 阅读层，界面仍为 Computer → App → Element。

正文位置与阅读预览：Text.ObjectRanges 对同次 Text.Children 原生对象调用 RangeFromChild，只操作范围克隆。原生端点比较决定位置关系，GetText 前缀长度决定 UTF-16 偏移；起点包含、终点不包含。对照捕获正文并在结束时复核 anchor，不搜索重复文字、不使用 CompareEndpoints 数值或 TextUnit.Character 数量冒充偏移。完整且无冲突时，Reading sequence 交织同次文字片段与原对象引用；完整正文和位置表继续保留。

## 验证及边界

新增 tests/fixtures/WindowsTextContextProbe.cs 与 tools/archive/v5/acceptance/windows-text-context.py。夹具使用真实 HWND／UIA COM 提供方，界面显示 RichTextBox、标题、描述和独立按钮。嵌入对象的位置在构造文本时独立记录；提供方逆序返回对象，端点比较故意返回 ±37，并拒绝通过字符串搜索或 Character 单位移动定位。

矩阵为 shared／exclusive × 正常 3 轮及 8 类边界／故障各 1 轮，共 22 轮：无法定位的对象、范围重叠、正文前缀不一致、循环阅读顺序、70,000 字长正文、非退化 caret、跨对象比较失败、拆开 Unicode 代理对。每轮核对完整公共 readText、原对象引用、实际选区、滚动、caret、焦点、前台、指针及 mutation 计数；另显式核验非活动插入点和按需 StyleId。exclusive 仅允许激活所选夹具，shared 要求前台不变。

原件涉及 1. 实现与依据、2. 协商、预算与完整性、3. 最小原生验收、4. Outlook 与腾讯会议、5. 回归与材料。

原件 `cua-programmatic-toolkit:docs/research/observation/windows-text-context-2026-10-16.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `91746c386fd7c155`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/research/observation/windows-text-context-2026-10-16.zh-CN.md)

[同月目录](INDEX.md)
