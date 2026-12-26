---
topics: ["window-observation"]
sources: ["cua-docs:evidence/sdk-rust-capture-reply-20261110/README.zh-CN.md"]
---

# Rust 截图回包准入与 PNG 异常保真

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结 Python SDK 树为 670551a2f8d2799bdefa641d114563fd3ac493c3。截图回包专项从 3f2c8c9ad4673f8ef3d7d195ca21b1d3856d5d08 派生为 dab812ad62e9f197f4ee90751718283daf99b465。独立的 PNG 异常修复叠加为 319bbdae829c3e86c3089947147871255bc46762。三个专项验证对象使用 macOS ARM64 CPython 3.11.16。

Connection 在协议 v6 回包准入阶段直接调用 Rust 截图回包解码器。窗口和桌面分别保留字段准入顺序、字段省略与显式空值的区别、时间戳、绑定、桌面引用以及坐标系校验。二维行列式保留原 Python 整数和浮点运算语义，防止大整数在计算前舍入改变准入。独立的时间戳和桌面观察 Python 入口调用相同 Rust 实现。原有 PNG 对象、元数据注册和复制回调继续复用。独立桌面目录及合成截图入口属于相邻专项。

原件 `cua-docs:evidence/sdk-rust-capture-reply-20261110/README.zh-CN.md`。 内容摘要 `44cd45e52006e941`。

[同月目录](INDEX.md)
