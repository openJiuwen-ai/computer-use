---
topics: ["window-observation"]
relations:
  verifies: ["I_20261019_cua-0016-0289f7439"]
sources: ["cua_issues:windows/issues/CUA-0016/verification.md"]
---

# [Windows] 富文本正文读取缺少原生行范围，无法辨别可见空白行 · 复验

CUA-0016 的复验。编目日期 2026-10-19 采用来源标明的日期。

2026-10-19，Asia/Shanghai。用户已授权同一会话自行验收，不冒称其他会话独立复核。候选 C12-native-line-reading-20261019：277个核心文件、10个附加文件、11份原始夹具文件固定，驱动SHA-256 e17fc47e98c02071b68b06301e78cf01ab595d57d13b37989f75039b10bead5c。原故障条件、机制边界及必要回归通过，可以关闭本项读取表示缺口；整体仍未达到GA。

冻结后原生边界 · 八项通过：夹紧、重复、未分段原文、较大单位、空文档、32项上限、正文变化、慢字段；每项实际67模块／显式驱动一致，前台未变，邻接文本读取、Select／focus／scroll和范围几何调用均0

慢字段后续读取 · 约0.516秒超时，原正文保留；等待自有提供方报告调用完成后，用原Binding读正文成功，Line.GetText计数仍1，没有重试失败字段

来源 `cua_issues:windows/issues/CUA-0016/verification.md`。

[复验对象 · \[Windows\] 富文本正文读取缺少原生行范围，无法辨别可见空白行](I_20261019_cua-0016-0289f7439.md) · [同月目录](INDEX.md)
