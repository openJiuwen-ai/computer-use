---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/sdk-rust-capture-payload-20261111/README.zh-CN.md"]
---

# Rust SDK 图片载荷校验与元数据身份

研发或验收记录。日期 2026-11-11 采用来源文件或批次日期。

协议 v6 窗口与桌面截图、概览截图和 SDK 合成图沿用同一个 decode_capture 入口。Rust 负责有序字段读取、结构校验、捕获范围和时间窗口校验、PNG 尺寸交叉核对、OCR 内容与几何约束，以及元数据登记和释放。PNG 类型、原解码器和 Python 弱引用回调保留。capture_metadata 只接受登记时的同一个 PNG 对象，内容相同的新对象不会取得原元数据。登记的时间、尺寸和字段对象不做强制转型。

捕获规则沿用布尔枚举、排除零的正数边界、错误字段顺序和嵌套错误形状。用户传入的字典、列表、字符串子类仍按原顺序执行成员测试、读取、迭代、长度、UTF-16 编码及去空白。视觉文字阶段先完成整批严格 UTF-16 长度统计，再判断总量和图像边界。可观察的生成器异常保留原类型、原因和上下文。数据表保留每个枚举的原 alternatives 列表对象，因为冻结版的 SchemaError.issues 会直接暴露该对象。同字段的多次拒绝共享该列表，不同字段使用各自的列表。

原件 `cua-docs:evidence/sdk-rust-capture-payload-20261111/README.zh-CN.md`。 内容摘要 `578aaf87be84cc1e`。

[同月目录](INDEX.md)
