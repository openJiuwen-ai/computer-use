---
topics: ["build-runtime"]
sources: ["cua-docs:jit-compilation/compile-package-interfaces-and-reuse-20261204.zh-CN.md"]
---

# Compile 生成包的接口与复用效果

研发或验收记录。日期 2026-12-04 采用来源文件或批次日期。

2026 年 12 月 4 日 · macOS · 评估提交 d2177a922cc763ecfa96ca0866a952d9d5b43e46（个人 Compile 分支，公共仓 PR #57）。[代码评审][pr]

结论 Compile 已经能把一次对话执行生成可导入的 Python 方法，在新文件、新参数和新会话中复用。留存的实验库里，当前版本能发现并绑定四个方法。TextEdit 和 Wireshark 的三组新对话都自行命中方法，只用一次模型调用，节省 76.2%–89.3% 总 token、55.9%–75.3% 对话时间。LibreOffice 库存公式在相同五行布局上一次成功、一次中断，小数格式在两个新配置中都卡在保存确认。腾讯会议的时间方法曾通过实机验收，旧包已无法直接绑定。同名文档错写和保存未落盘足以阻止将现版本评为 GA。

原件涉及 1. 生成的包与接口、2. 当前版本的桌面复测、3. 普通对话复用的 token 与耗时、12 月 4 日当前版本、11 月 23 日至 12 月 2 日的历史对照、4. 已复现的缺陷与影响。

原件 `cua-docs:jit-compilation/compile-package-interfaces-and-reuse-20261204.zh-CN.md`。 内容摘要 `08acbd354cfd74c7`。

[同月目录](INDEX.md)
