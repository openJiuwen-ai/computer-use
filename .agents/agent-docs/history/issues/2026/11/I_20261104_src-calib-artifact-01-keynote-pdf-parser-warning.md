---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-ARTIFACT-01-keynote-pdf-parser-warning.md"]
---

# CALIB-ARTIFACT-01：Keynote 导出 PDF 的解析提示

原始问题快照 `CALIB-ARTIFACT-01-keynote-pdf-parser-warning`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：应用与产物工具；归因证据：已确认。

原Keynote导出PDF的xref把6/18/19标为in-use却给offset0，直接指向PDF文件头；pypdf提示准确对应三项。其他非零in-use均指向本对象，既有Poppler两页及内容检查通过，SDK未写PDF字节。


## 定位或复核

状态：待评估，尚无项目缺陷结论。归属：应用导出产物／解析器兼容性线索。发现日期：2026-10-28。关联任务：D08-027。

协调者对项目通过 Keynote 导出的备注页 PDF 进行独立 pypdf 校验时，解析器输出 Ignoring wrong pointing object 6 0 (offset 0)，对象 18、19 也有同类提示。pypdf 仍成功提取两页及各自正确的备注文字，Poppler 成功渲染两页，视觉核对未见缺字或裁切。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-ARTIFACT-01-keynote-pdf-parser-warning.md`。

[同月目录](INDEX.md)
