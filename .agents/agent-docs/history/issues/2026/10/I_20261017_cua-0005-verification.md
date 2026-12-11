---
topics: ["input-routing", "window-observation"]
relations:
  verifies: ["I_20261017_cua-0005"]
sources: ["cua_issues:windows/issues/CUA-0005/verification.md"]
---

# [Windows] Windows paste直接发布LF为CF_UNICODETEXT，原生多行Edit实际显示为一行 · 复验

CUA-0005 的复验。编目日期 2026-10-17 采用来源标明的日期。

同会话依用户自行验收授权，停止产品改动并冻结 C9-native-rich-paragraph-source-20261018。272个核心文件、5个附加文件、每轮实际128模块及驱动 1e662e1bd2891a05c6c8f5a3a47df7202ad6ad2c7b7d6ee9ff9e1d904db9e6c3 一致。

三个新原生进程、三个重置环境中，原始 LF、中文/emoji、空行、末尾换行在 classic Edit 实际四行、一次 Ctrl+V、guard不变；选区插入和一次撤销完成。Rich20/50 相邻回归及另两个纯文本/系统 Edit 模拟进程也正确；C6 的原始尾行失败仍保留，不抹去。Windows CR/LF/CRLF 发布字节族的合同与混合换行既有回归通过。全量1720项（1644通过、76跳过），0失败。

真实 Notepad 的自有新标签实际 Ln4 Col1、中文/emoji和空行/尾行正确，readText为相同逻辑原文；确认不保存并关闭该标签。真实 Outlook Web 自有草稿 CUA_C9_WebLF_1019\n末行 中文 😀 读回一致、主题保持正确，确认丢弃且未发送。主题首次回执没有即时观察到变化，后续确认已异步更新，没有重输；不记为最终失败。新建/关闭时的过早观察或断言失败都在原始记录保留，未重放已执行动作。

来源 `cua_issues:windows/issues/CUA-0005/verification.md`。

[复验对象 · \[Windows\] Windows paste直接发布LF为CF_UNICODETEXT，原生多行Edit实…](I_20261017_cua-0005.md) · [同月目录](INDEX.md)
