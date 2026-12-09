---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d13-062-exact-image-scope-candidate/landing-scope-review.zh-CN.md"]
---

# 36c2801 与 fe0b1b0 的合入边界

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

当前主线 fe0b1b00bbd3cc1e98cea476b27305f780d5f918 相对候选基线 ad07130 仅调整原生 AX focused-list 采集顺序，并补对应原生测试。候选 36c2801f4529e006e03622c50031c7f9dbc3ee3c 改动三个 Python 读取和图像模块及一个测试文件，两者文件无重叠。主线 AX 改动可以改变树读取结果和时序，因此集成产物仍需用确切签名驱动复核，AB002 保持旧驱动 SHA 一致是用来隔离 Python 交付效果。AX 采集改动 候选验证

候选只在保留原组件的成功读取复验中生成随截图保存的证据。原捕获 ID、坐标和像素保持；源、后验、合成目录必须确认该原生成员的相同 session、surface、instance、root 和已知父链，禁止未证实的父关系及结束证据。原生协议已经拒绝重复 surface 身份和同时存活、结束的同一身份。树补采替换其来源观察时，图像仍凭自身的证据和当前目录进行核对。完整目录本身的判定没有改动。候选生成 合成边界 协议目录校验

原件 `cua-docs:evidence/replay-200-20261108/catalog/d13-062-exact-image-scope-candidate/landing-scope-review.zh-CN.md`。 内容摘要 `c160cea0452dca62`。

[同月目录](INDEX.md)
