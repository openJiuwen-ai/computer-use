---
topics: ["build-runtime"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d11-012-inkscape-drag-ab/gtk3-package-provenance.md"]
---

# [macOS] Inkscape 1.4.4 macOS GTK package provenance

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

The archived Worker01 arm64 inventory binds Inkscape bundle version 1.4.4 and build 34085 to embedded libgtk-3.0.dylib and libgdk-3.0.dylib. Both have Mach-O current version 2420.32.0 and compatibility 2420.0.0. GTK SHA-256 is 95572118d44bdc2d0a8d6368d145069af8182216eb577f596113f47edcefdce2.

The 1.4.x packaging maintainer’s merged pipeline 0.82 update explicitly names GTK 3.24.51. Its CI diff replaces the older release pin with ICM_REPO_URL= and ICM_REPO_REF=a2b53fc7, initializes recursive submodules and installs the JHB-built dependency DMG. This is independent provenance for the 1.4.x packaging line.

原件 `cua-docs:evidence/replay-200-20261108/catalog/d11-012-inkscape-drag-ab/gtk3-package-provenance.md`。 内容摘要 `168483c0898ccac7`。

[同月目录](INDEX.md)
