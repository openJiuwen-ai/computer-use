---
topics: ["target-binding", "build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-ADOBE-01-bundle-identity-change.md"]
---

# VMRUN-ENV-ADOBE-01 — Adobe 安装路径与 bundle identity 变化

原始问题快照 `VMRUN-ENV-ADOBE-01-bundle-identity-change`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：环境前置；归因证据：已确认。

已有两次实文件/签名证明安装从Reader路径变为Acrobat.Pro，SDK3090文件完整且无EILSEQ，属于实际软件安装身份漂移而非SDK目录映射或已证坏盘。


## 定位或复核

状态：环境变化待归因；实际任务能力/许可影响待核。尚无新的SDK/磁盘损坏证据，不改原任务源或旧判定。

实例：健康重建后的computer-use-macos-worker-01（.11），批准SDK70ad/68e。22:02:32Z准备证明中，/Applications/Adobe Acrobat Reader.app/Contents/Info.plist与Contents/MacOS/AdobeReader均完整可读并有SHA，Reader deep strict codesign0。该原证明为runs/2026-10-29-macos-vm-development-76/clean-rebuild-restage.json。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-ADOBE-01-bundle-identity-change.md`。

[同月目录](INDEX.md)
