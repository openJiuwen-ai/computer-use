---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/libreoffice-acceptance.zh-CN.md", "document-revision:adf5364df62ec2d4ed4a867c2c605334ca348296"]
---

# LibreOffice 实测优化与验收

研发或验收记录。日期 2026-09-14 采用来源标明的日期。

日期：2026-09-14。任务：使用本项目的 computer_use MCP 操作 macOS 虚拟机中的 LibreOffice，把 Student_Level_Fill_Blank.xlsx 的 B1:E30 中空白单元格填成上方单元格的值。

本次瓶颈主要在输入事件、窗口映射和重复等待。只修改提示词、增加截图或延长等待，不能解决输入发错路径、截图对应错窗口等问题。此次保留 Computer → App → Element 和现有公开 API，修改后端行为、观察信息与 Skill 操作指导。

## 验证及边界

系统焦点仍可能由应用桥接层延迟报告，不能仅凭 focused 就认定 Calc 选中了目标范围。此测试同时检查名称框、实际单元格及保存文件。

独立比较验证内容与公式，不保证 XLSX 二进制或所有格式元数据完全不变；LibreOffice 保存会重写部分字体、列宽等格式元数据。本次没有修改其序列化行为。完全相同标题与几何且无法唯一识别的多窗口仍会明确失败；shared 模式也不会为了执行不支持的操作自动抢占前台。此次验收覆盖当前 macOS 虚拟机与 LibreOffice，不代表 Windows/Linux 后端或所有显示布局已验证。

原件涉及 分析与实现、效率结果、验收方式与结果、验证边界。

原件 `cua-programmatic-toolkit:docs/libreoffice-acceptance.zh-CN.md`。 版本 `adf5364df62ec2d4ed4a867c2c605334ca348296`。 内容摘要 `573c88329f19e69b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/adf5364df62ec2d4ed4a867c2c605334ca348296/docs/libreoffice-acceptance.zh-CN.md)

[同月目录](INDEX.md)
