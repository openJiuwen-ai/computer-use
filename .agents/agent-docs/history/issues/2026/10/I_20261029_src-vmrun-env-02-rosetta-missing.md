---
topics: ["build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-02-rosetta-missing.md"]
---

# VMRUN-ENV-02：已安装Slicer但客体未安装Rosetta，首次启动受阻

原始问题快照 `VMRUN-ENV-02-rosetta-missing`。日期 2026-10-29 采用来源标明的日期。

## 来源所载现象

状态：Rosetta／官方同版本安装已恢复，既有进程随后正常显示首次提示与主 GUI 并加载独立数据；原首 read 超时仍保留。首次运行后 codesign 资源集合校验失败，新增资源增量比对及正常再次启动待验证；不等同二进制改变或 popup 修复。

worker-02 部署e9e5d45 popup诊断driver55674cbf…后，首次项目 slicer.read(view="both") 启动返回 NSOSStatus -10669 / effect possible。随后只读listApps确认Slicer未运行；桌面图显示“To open Slicer, you need to install Rosetta”。修复者没有重放启动或点击安装。安装清单中的present不等于运行依赖就绪。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-02-rosetta-missing.md`。

[同月目录](INDEX.md)
