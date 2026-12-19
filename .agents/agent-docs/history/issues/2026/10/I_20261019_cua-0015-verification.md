---
topics: ["input-routing"]
relations:
  verifies: ["I_20261018_cua-0015"]
sources: ["cua_issues:windows/issues/CUA-0015/verification.md"]
---

# [Windows] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行 · 复验

CUA-0015 的复验。编目日期 2026-10-19 采用来源标明的日期。

三个自有原生 GUI 新进程、三个重置执行环境均完成公开 SDK 的“读取 → classic / Rich20 / Rich50 粘贴 → 选区插入 → 格式检查 → 一次撤销 → 再读取”。三个编辑器均实际四行、中文/emoji字符串完整、每次一个 Ctrl+V，guard 不变；Rich20/50 的逐字符字体、颜色、对齐与原生 Unicode 插入一致，前后片段格式不变，富文本尾段场景可一次恢复原 RTF。原始截图及真实 EM_GETLINECOUNT 保留。旧版控件的 emoji 字形显示由其原生字体能力决定，不把字符串完整宣称为修复字形渲染。

另两个新进程分别验证 TM_PLAINTEXT 和 SES_EMULATESYSEDIT：两类 RichEdit 仍四行，没有多加终止符。原生机制矩阵 144 例、实际 OS 剪贴板独立复制六种竞争条件通过；这些诊断不冒充公开 SDK 控制了全部时间交错。

C9 全量 1720 项，1644 通过、76 按条件跳过、0 失败；驱动构建、API/三平台 Skill 生成一致性与301份文档检查通过。没有 macOS/Linux 实机新结论。

来源 `cua_issues:windows/issues/CUA-0015/verification.md`。

[复验对象 · \[Windows\] 原生 Unicode RichEdit 粘贴纯文本时消费最后一个换行](I_20261018_cua-0015.md) · [同月目录](INDEX.md)
