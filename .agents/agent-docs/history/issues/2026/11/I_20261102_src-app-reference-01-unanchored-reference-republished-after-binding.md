---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/APP-REFERENCE-01-unanchored-reference-republished-after-binding.md"]
---

# APP-REFERENCE-01：已绑定工作窗口的旧编号被重新当作无窗入口发布

原始问题快照 `APP-REFERENCE-01-unanchored-reference-republished-after-binding`。日期 2026-11-02 采用原件引用的最早有日期批次。

## 来源所载现象

状态：共性公共引用生命周期缺陷已修复并验证，已合入87006073。归属：项目引用与实例身份；priority=null，不套用已确认写入错投优先级。

真实公开链的协议peer还原：Computer.read发布无窗应用引用u，app(u).read随后绑定rootA；完整目录确认A消失后，旧App按约定失效。再次listApps却沿未锚key重新发布u，Computer.app(u)复用已经固定且失效的旧App，无法作为新的无窗入口使用。


## 定位或复核

作者b5a91389、Root87006073的受跟踪树与实测Stage f879bd27完全一致。引用服务只在原App首次绑定根时晋升原编号，删除其未锚别名；已有同根别名保留。编号被LRU淘汰时不撤销已持有App的原生身份，独立Window不继承App的公共选择编号；未改缓存或退休守卫。

同最终测试旧红／新绿、91项作者回归及架构／质量检查通过。Stage组合4186 passed、142 skipped、13973 subtests；Root合入后165 passed、262 subtests。Native/backends整棵子树未变，复用同源标准签名驱动4f5e4e46，未重编译。


来源 `cua_issues:historical/source-records/cua-dataset/APP-REFERENCE-01-unanchored-reference-republished-after-binding.md`。

[同月目录](INDEX.md)
