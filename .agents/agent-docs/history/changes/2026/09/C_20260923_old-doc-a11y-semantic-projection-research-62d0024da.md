---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/a11y-semantic-projection-research.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# 成熟无障碍实现对展示投影的启示

研发或验收记录。日期 2026-09-23 采用来源标明的日期。

已有成熟机制可借鉴，尤其是 NVDA/Orca 的简化导航和语义分类、Chromium 的名称计算与树投影分层。三者都没有提供可以直接用于任意桌面应用、保证语义完整且适合 LLM 的现成跨平台展示库。我们的原始树与展示树分离方向合理，需要改进的是两者之间的语义判断。

最小的改进是分开三个问题：

## 验证及边界

本项目 macOS 采集中的 focusable 来自 AXFocused 属性可写；它不能证明元素是文本编辑器。staticText 的零长度选区也会采集。当前 DTO 没有 editable/readOnly/nameFrom；valueExpected 虽有定义，macOS 采集尚未实际赋值。代码见 ApplicationAccess.swift、AccessibilityTree.swift与 Node DTO。

当通用展示规则确实需要更多语义时，再补有来源、可区分 unknown 的内部事实。不能用 AXValue 不可写推断用户不能编辑，也不能因缺少 editable 就推断只读。输入路线已有自己的确认过程，不应被展示层的压缩分类替代。

原件涉及 1. NVDA：原始对象之上的简化导航、2. Orca：布局、标签与文本状态分别处理、3. Chromium/Blink：名称计算与忽略判定分离、4. 操作系统已经提供的基础、5. 我们可以先做的最小调整、后端信息的边界。

原件 `cua-programmatic-toolkit:docs/research/observation/a11y-semantic-projection-research.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `56d92fdac32d265c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/observation/a11y-semantic-projection-research.zh-CN.md)

[同月目录](INDEX.md)
