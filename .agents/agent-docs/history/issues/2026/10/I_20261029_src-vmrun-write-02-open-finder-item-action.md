---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-02-open-finder-item-action.md"]
---

# VMRUN-WRITE-02：RStudio文件选择器Open Finder item原生动作返回AX-25205可能已执行

原始问题快照 `VMRUN-WRITE-02-open-finder-item-action`。日期 2026-10-29 采用来源标明的日期。

## 来源所载现象

状态：已评估遗留（第二类：提供者状态约束，正常选择／Open 已验证可绕过）；不记为 SDK 修复。

D16-003 mcp-019 对文件选择器中目标脚本对象执行原生 Open Finder item，回执AX-25205/effect possible，后续观察未打开目标。执行者先观察，再换项目文件列表的独立导航路线；不能把可能派发改记为none或盲目重放。本案与长路径Go To输入不同公开操作、分开保留。


## 定位或复核

本节取代上节“尚未取得 lease”的历史检查点。独立 run 为 runs/2026-10-29-macos-vm-repair-openfinder-01；实际 guest SDK 为集成 767c5db0c510715f63f349b7455c8feaf2efe461、driver SHA256 49ec9d39195d5fe0241d0e84acc50e9f0c7d0dd158268038ba9db6093668831d，exclusive，RStudio 2026.10.1+239。未修改 SDK 或运行包。

关闭旧 GoTo/chooser 后，以新的原生 OpenPanel 列视图导航到仅含注释的隔离目录。client/mcp-540d8af3d9e1-025.json 与 028.json 证实正确目标1573/native i1pj6aq26b3s:t1600，值 target.R、URL ，enabled=true、selected=false；AXPosition (2090,297)、size (55,18)，超出 chooser bounds (160,203,880,448)，横滚条值0；目标声明 AXOpen/Open Finder item。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-02-open-finder-item-action.md`。

[同月目录](INDEX.md)
