---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/research/control/rstudio-selected-text-2026-10-29.zh-CN.md", "document-revision:a813e08ec311d4e9e3fc35720ac34586ef6d0c47"]
---

# RStudio Console：可写 SelectedText 与实际编辑能力

研发或验收记录。日期 2026-10-29 采用来源标明的日期。

VMRUN-WRITE-04 的原始 D16-006 记录来自源码 767c5db0、驱动 SHA-256 49ec9d39195d5fe0241d0e84acc50e9f0c7d0dd158268038ba9db6093668831d。正确 Console 上两次 typeText 返回原生编辑已派发但没有文字，随后独立 paste 可见。第一次输入与 Return 之间没有观察；第二次独立输入后有空后态。原现场仍开着 D16-004 项目和旧源文件，这项初态偏差与 Console 操作分别记录，不能把它当成干净 D16-006 起点。

2026-10-29 在独占 worker02、同一原版驱动上另开独立空项目，重新观察并绑定 Console，完成了受限基线探针。没有使用浏览器执行路线、DOM 写入或宿主桌面操作。

原件 `cua-programmatic-toolkit:docs/research/control/rstudio-selected-text-2026-10-29.zh-CN.md`。 版本 `a813e08ec311d4e9e3fc35720ac34586ef6d0c47`。 内容摘要 `dba86cdefd948e71`。

[同月目录](INDEX.md)
