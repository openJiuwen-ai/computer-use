---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-STATE-01-rstudio-source-reference.md"]
---

# VMRUN-STATE-01：RStudio编辑保存后旧Source按钮引用被拒绝，重读后新引用可执行

原始问题快照 `VMRUN-STATE-01-rstudio-source-reference`。日期 2026-10-29 采用来源标明的日期。

## 来源所载现象

状态：已验证解决并合入正式 d37ec9702b663000a1e6bc1a2c9de9f25df052cf，范围为Source空Title且同一原对象/唯一owned静态caption连续性；35场景、三条真实故障红绿、10组相邻、原API一次首效及正式清理门全过。Root精确FF、复用同一f3eb签名App/严格验签通过，未重测/重建/GUI；startup观察预算问题独立待修。旧D16未记录的字段不回填，旧评分不改。

D16-001 第二会话ex8：编辑器第三段paste和Cmd+S已执行，随后element(218).click() Source被identity/document changed拒绝，effect none；原对象218来自更早观察。后续read(both)返回新Source722，ex10首次click执行脚本。不能以任务得到输出抹掉原拒绝，也不能只凭新引用成功判SDK错误。须核对原对象是否确实销毁/换文档，以及项目是否在原目标仍有效时过度拒绝。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-STATE-01-rstudio-source-reference.md`。

[同月目录](INDEX.md)
