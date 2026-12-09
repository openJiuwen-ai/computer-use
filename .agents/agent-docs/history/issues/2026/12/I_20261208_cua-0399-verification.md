---
topics: ["build-runtime", "verification"]
relations:
  verifies: ["I_20261207_2334_cua-0399-d12-038-runner-invalid-noaudio-flag"]
sources: ["cua_issues:issues/CUA-0399/verification.md"]
---

# [macOS] Blender 启动夹具传入不受支持的 --noaudio · 复验

CUA-0399 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08 复核原批夹具和产物，归因为应用启动参数。验收启动参数在本批脚本改为 Blender 支持的 -noaudio；原轮在 GUI 调用前即失败。恢复轮生成 1200×800 PNG，读出 AgX 与 sRGB，原项目未被修改。

复核沿用原轮产品与证据。后续运行仍按当前源码和驱动版本独立记录。

tasks/D12-038/attempt-004/control/attempt.json

来源 `cua_issues:issues/CUA-0399/verification.md`。

[复验对象 · \[macOS\] Blender 启动夹具传入不受支持的 --noaudio](I_20261207_2334_cua-0399-d12-038-runner-invalid-noaudio-flag.md) · [同月目录](INDEX.md)
