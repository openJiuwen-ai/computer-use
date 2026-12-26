---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/native-values-window-catalogue-fixes-2026-10-13.zh-CN.md", "document-revision:58fce35b95ffc01d625af43d387a9e5e624a1282"]
---

# 原生值与窗口目录修复（2026-10-13）

研发或验收记录。日期 2026-10-13 采用来源文件或批次日期。

返回观察研究 · 读取设计 · 已知问题

本轮处理多应用损害检查发现的独立读取问题。日历的部分 Value 未被编码、访达的辅助入口编号过期发生在压缩之前；微信可见内容未进入 AX 是另一类问题。修复不按应用名称分支，不修改控制／输入策略。

## 验证及边界

机制测试使用 NativeValueProbe.swift：负的原生日期、先于可视子项出现的对象值，以及仅经 Value 可达的对象。Swift 编码测试检查日期、非有限值和未登记对象；Python 测试检查 UTC／负数／小数、原始事实与详情保留、引用回读映射和非法 token。窗口夹具在总览采集后替换辅助身份，断言当前选择可读、旧选择拒绝、没有第二轮截图。

实机通过 SDK 读取一个自建夹具和五个已有应用，操作轨迹中没有 execute，全部 begin 为 read。自建夹具单独在后台启动；未向业务应用发送点击、键盘或聚焦命令。日历、微信和夹具的截图已人工复核。

原件 `cua-programmatic-toolkit:docs/research/observation/native-values-window-catalogue-fixes-2026-10-13.zh-CN.md`。 版本 `58fce35b95ffc01d625af43d387a9e5e624a1282`。 内容摘要 `167b71f0609d6086`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/58fce35b95ffc01d625af43d387a9e5e624a1282/docs/research/observation/native-values-window-catalogue-fixes-2026-10-13.zh-CN.md)

[同月目录](INDEX.md)
