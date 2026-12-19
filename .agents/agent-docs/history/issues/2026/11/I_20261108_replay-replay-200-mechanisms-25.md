---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#25"]
---

# OpenSCAD 渲染与 macOS 麦克风授权事件

200 项回放的历史复盘。按来源文件或批次日期登记。

OpenSCAD 发出真实麦克风请求，模型全局点击拒绝并写入系统权限。

Worker02 使用 e1dae3b68563f4fe409ead1fa571b1123e3ae889 和 OpenSCAD 2021.01。任务进程 PID 12276 由操作员启动，命令行指向自有 main.scad，同一客体另有既有 OpenSCAD PID 384。系统实际提示的主体是 org.openscad.OpenSCAD PID 12276。最贴合时序的触发路径是 F6 启动 CGAL 渲染，随后自有 OpenSCAD 在渲染完成附近检查麦克风，Core Audio 代该进程发起真实权限请求。

原生 F6 正确派发。应用内部请求的触发函数与冻结契约差异独立记录。

来源 `cua_issues:historical/replay-200-mechanisms.md#25`。

[同月目录](INDEX.md)
