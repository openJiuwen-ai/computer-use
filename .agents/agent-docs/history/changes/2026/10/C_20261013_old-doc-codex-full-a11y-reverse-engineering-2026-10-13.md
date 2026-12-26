---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/codex-full-a11y-reverse-engineering-2026-10-13.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# Codex full 无障碍展示：静态逆向证据与借鉴边界

研发或验收记录。日期 2026-10-13 采用来源标明的日期。

Codex 的短输出来自一套明确的树转换与语义展示管线，并非仅仅把 AX 树换一种缩进打印：

原生服务取得界面树后，运行默认转换管线，关联标题、归并可选择项的内容、裁剪部分子树、合并包装层、处理重复文字、链接和连续文本。

## 验证及边界

不能仅凭最终输出较长，就判断必须新增“精简／详情”模式。应先检查 Codex 实际执行的规则，区分结构合并、字段表达和有损省略，再决定是否修改接口。

本次重新通过 REA open_binary 核对目标，SHA-256 与第 2 节一致。深度反编译 provider 仍不可用，因此继续使用 LLDB 离线反汇编、Swift 符号／协议 witness，以及 dyld_info -fixups 的真实导入绑定。没有运行或附加目标服务。新增证据保存于 .artifacts/rea/2026-10-13-a11y-followup/；不要将这些普通本地分析文件称为新的 REA 反编译 Evidence。

原件涉及 1. 结论、2. 证据来源、版本与方法、2.1 既有材料、2.2 本次目标身份、2.3 证据强度、3. full 读取到模型文本的链路。

原件 `cua-programmatic-toolkit:docs/research/observation/codex-full-a11y-reverse-engineering-2026-10-13.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `fda869a42308d571`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/observation/codex-full-a11y-reverse-engineering-2026-10-13.zh-CN.md)

[同月目录](INDEX.md)
