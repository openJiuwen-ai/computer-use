# 从真实案例查找证据

这里保留当时的实验和结论。按当前故障选择对照时，从[故障定位手册](../project/troubleshooting/INDEX.md)进入。

| 看到了什么 | 当时怎样区分原因 | 从哪份记录继续 | 现在如何排查 |
| --- | --- | --- | --- |
| 定向点击发了一对完整鼠标事件，页面没变 | DSH 的「实验性插件 → 更多」在定位过程中退活。让同窗目标在发送首次 mouseDown 前按需准备活动态后，元素和定向坐标各一次打开详情。同一份 PR 还记录了真人持续输入时仍未打开的对照。 | [macOS · !48 的两组实测](features/2026/12/F_20261201_1952_public-pr-48.md) | [已派发但无效](../project/troubleshooting/ineffective-actions.md) |
| 点击返回成功，下一次读到日期字段仍然收起 | 日历原件只证明“派发后读回折叠”。独立观察发现字段已展开，随后查询未聚焦静态标签的选区范围才把它收起。 | [macOS · CUA-0415 原现象](issues/2026/12/I_20261208_0125_date-fields-collapse.md) · [修复与验证边界](bugfix/2026/12/B_20261209_1031_selection-range-observation.md) | [回读撤销效果](../project/troubleshooting/ineffective-actions.md) |
| 已观察到控件，普通点击却没有候选 | 在原窗口保留两个同名复选框，分别做 AXPress 并独立读回各自状态。此对照能检验可行路线有没有被漏掉，也能暴露点错相邻控件的错误。 | [macOS · CUA-0459，含 Wireshark 对照](issues/2026/12/I_20261208_cua-0459.md) · [原卡复验](issues/2026/12/I_20261208_cua-0459-verification.md) | [候选缺失](../project/troubleshooting/rejected-actions.md) |
| 已读到 Windows 按钮，按语义路径却找不到 | 直接对按钮执行 Invoke，接收端回调一次。阻塞在上游路径搜索：匿名布局仅提供 ScrollIntoView 就被列成独立交互边界。 | [Windows · CUA-0013 原件](issues/2026/10/I_20261018_cua-0013.md) · [修复](bugfix/2026/10/B_20261018_cua-0013-repair.md) | [定位被拒](../project/troubleshooting/rejected-actions.md) |
| 准备已改变接收者，粘贴仍按旧对象被拒 | Chromium 原窗口共享就绪后，同一 WebArea 内的接收者证据没有更新。原卡分别记载了粘贴、页面可见性和待复验范围。 | [macOS · CUA-0258](issues/2026/11/I_20261121_cua-0258-hidden-ordinary-paste-receiver.md) | [接收者变化](../project/troubleshooting/wrong-target.md) |
| 坐标或对象动作回报派发，应用仍未提交选择 | Calc 需分别观察排序字段和原弹层是否退出。腾讯会议预约入口的早期对照仅确认发送与消费不同，原件保留首次坐标点击无效的待定位状态。 | [macOS · Calc 原选项](issues/2026/11/I_20261121_cua-0233-calc-sort-popup.md) · [腾讯会议预约入口](issues/2026/10/I_20261022_cua-0026.md) | [应用消费条件](../project/troubleshooting/ineffective-actions.md) |
| 已选页面的一条点击路线不可用，整个操作随即被拒 | 从原问题核对 Linux 已选页面的控件行为，再沿公共修复核对可用路线、相邻行为和回归范围。 | [Linux · 公共 #26](issues/2026/12/I_20261208_2057_public-issue-26.md) · [!77 修复](bugfix/2026/12/B_20261209_1121_public-pr-77.md) | [单条路线不可用](../project/troubleshooting/rejected-actions.md) |
| 原坐标和窗口都没有变，双击第二次却点到了别的控件 | 首按触发了同一位置的按钮替换。分别记录每次按下实际命中的控件，才能看见偏差。 | [macOS · CUA-0147](issues/2026/11/I_20261121_cua-0147-chromium-double-click-delayed-receiver.md) | [错投](../project/troubleshooting/wrong-target.md) |
| 写入已经生效，验证失败后又出现多笔记录 | 逐次对齐请求、账本记录和验证异常。三次模型调用各有一次写入。 | [macOS · CUA-0475](issues/2026/12/I_20261208_cua-0475.md) | [重复执行](../project/troubleshooting/repeated-actions.md) |
| 结束时前台正常，操作期间用户仍看到遮挡 | 调用内采样发现原生菜单一度改变层序。只看前后台的最终结果会遗漏这段影响。 | [macOS · CUA-0159](issues/2026/11/I_20261121_cua-0159-native-menu-order-transient.md) | [前台干扰](../project/troubleshooting/foreground-interference.md) |
| 能读到图像，反复读取窗口树却失败 | 驱动已经采到节点，描述字段的详情校验阻断了交付。 | [Windows · CUA-0033](issues/2026/11/I_20261116_cua-0033.md) | [观察缺失](../project/troubleshooting/missing-observation.md) |
| 两个窗口共等近一分钟 | 暂停采集服务后，第二个窗口重复获得完整采集期限。按剩余时间采集并验证原树可用。 | [macOS · CUA-0456 预算对照](issues/2026/12/I_20261208_cua-0456-budget-verification.md) | [性能与预算](../project/troubleshooting/performance.md) |

还可以按[技术主题](indexes/topics/INDEX.md)、[旧问题号与 PR](indexes/sources/INDEX.md)或[批次与来源](COVERAGE.md)继续查。[返回演进档案](INDEX.md)
