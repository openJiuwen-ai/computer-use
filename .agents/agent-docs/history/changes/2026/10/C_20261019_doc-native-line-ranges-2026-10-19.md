---
topics: ["window-observation"]
relations:
  related: ["I_20261019_cua-0016-0289f7439"]
sources: ["cua_issues:windows/issues/CUA-0016/evidence/20261019-C12-progress/source/docs/research/observation/windows-native-line-ranges-2026-10-19.zh-CN.md", "cua-programmatic-toolkit:docs/research/observation/windows-native-line-ranges-2026-10-19.zh-CN.md"]
---

# [Windows] Windows 原生行范围：C12 候选

研发或验收记录。日期 2026-10-19 采用来源文件或批次日期。

Microsoft将GetText的纯文本与TextUnit.Line分别定义；行单位可能来自视口换行，不支持时可回退更大单位。端点比较只提供顺序，不提供UTF-16距离。本实现不从端点差值或字符移动量推算偏移。文本范围、文本单位、单位展开。

参考固定 NVDA 732d1ce2f0f051da3ef1e6a6247c64cf04596337 的 iterUIARangeByUnit：克隆、限定原范围、端点前进和重复检测。此处另用正文前缀长度与锚点校验位置，对未分段原文和停止移动保留partial；没有复制其最后余段作为一个单位的行为，也没有采用应用名称适配。对应源码。

## 验证及边界

本机原始材料位于项目 .artifacts/ga-native-lines-20261019-120806。C12原型v1对合法标记边界过度拒绝，失败保留；v2经公开Element.read取得四个范围，readText仍为26单位，没有选择／聚焦／输入。初始记录脚本错误使用AppObservation.native，已修正为tree.native，未算作产品成功。

受控原生UIA提供方的八项原型边界通过：范围夹紧、无进展、原文间隙、较大单位、空文档、32项上限、正文变化、可选慢调用。所有邻接文本读取计数、动作计数和几何查询计数为0；变化时撤销位置，慢调用约0.484秒返回原正文及timeout，没有重试。另有8项Python语义测试及14个原生查询／主文本范围断言通过。它们是原型证据，不冒充冻结后的完整验收。

原件 `cua_issues:windows/issues/CUA-0016/evidence/20261019-C12-progress/source/docs/research/observation/windows-native-line-ranges-2026-10-19.zh-CN.md`。 内容摘要 `be6fc71a2befd155`。

[相关 · \[Windows\] 富文本正文读取缺少原生行范围，无法辨别可见空白行](../../../issues/2026/10/I_20261019_cua-0016-0289f7439.md) · [同月目录](INDEX.md)
