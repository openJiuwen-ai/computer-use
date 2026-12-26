# macOS 前台读写延迟实验

当前 SDK 的前台图文读取、写后回读和长网页测试见[本机延迟报告](FOREGROUND_LATENCY.md)。下文保留早期可行性实验及其复现方法。

**常驻会话下，轻量读取和全局单击各自达到 P95 < 100 ms 在部分场景可行。长网页仍会超时。**
最佳预测指标是每次实际查询了多少个 AX 对象。屏幕上同样显示 60 个按钮，3,000 按钮的平铺网页读取 P95 为
214.8 ms，使用表格行结构的同等网页为 23.5 ms。

实验独立放在手工测试目录。`Reader.swift` 是常驻的轻量读取器，`Fixture.swift` 提供可核对的 AppKit 和
WebKit 测试窗口，`bench.py` 调用当前工作树的同步 Python SDK。`short-click.patch` 只应用到临时驱动副本。
没有改动 SDK 默认行为。

## 本机测量

macOS 26.6.1，Apple M5 Pro，Python 3.11.16，Swift 6.4.2。源码和可编辑安装的 `computer_use` 为
`experimental` 上的 `729b3099`，版本 0.0.1。原版和实验版均使用 Release 构建、父进程授权。
两个驱动的 SHA-256 前缀分别为 `c9bb2a51ff005fdd` 和 `021d4f771f80f8f8`。

### 真实前台窗口

每个应用取当时打开的一个前台窗口，只读。每次新建读取进程，首帧单列，此后连续 100 次。
读取从 Python 发出请求开始，到收到完整的节点列表并完成 JSON 解码结束。单位为毫秒。

| 应用 | 访问 / 返回节点 | 含进程启动的首帧 | P50 | P95 | 最大值 |
|---|---:|---:|---:|---:|---:|
| Finder | 132 / 112 | 109.1 | 13.9 | 21.2 | 25.2 |
| VS Code | 288 / 287 | 105.8 | 16.5 | 19.3 | 20.9 |
| Chrome | 1,122 / 364 | 152.6 | 56.0 | 62.2 | 63.0 |

300 次均未报告整节点 AX 查询失败或触发节点上限。窗口几何相交只能近似可见性，未逐个核对遮挡、折叠、
弹出层或屏幕上的全部文字。真实应用在测试前已有 SDK 读取，首帧没有计入应用启动或首次启用无障碍的成本。
原版 `app.read(view="tree", full=True, window=...)` 每个应用另测 3 次，中位数约为 227、395、1,520 ms。
该接口带有完整 SDK 观察和展示语义，样本也较少，仅供量级参考。Chrome 的 SDK 窗口标题与 AX 标题未完全匹配，
无法据此计算同窗加速倍数。

### 动态点击与翻页

每页 6 列 × 10 行。通过全局输入点击不同位置的按钮或按 `n` 后滚动一页。每次重新查询窗口，
比对当前页 60 个按钮的完整编号集合，最后一次操作后再次核对。输入前检查焦点、进程和点下的按钮，
输入后检查 SDK 的 `globalHID` 记录及 AppKit 按钮回调或网页 JavaScript 回执。点击回执还核对光标位置。
任何不符即停，不自动重试。下表均为完整跑通组，单位为毫秒，P95 用最近秩法计算。

| 测试窗口 | 总按钮 | 点击次数 | 访问节点 | 读取 P95 | 点击确认 P95 | 读取至点击确认 P95 |
|---|---:|---:|---:|---:|---:|---:|
| AppKit | 600 | 100 | 603 | 22.7 | 60.9 | 80.0 |
| WebKit 平铺 | 180 | 50 | 187 | 24.0 | 60.6 | 80.0 |
| WebKit 平铺 | 600 | 100 | 607 | 50.8 | 59.7 | 109.7 |
| AppKit | 3,000 | 50 | 3,003 | 82.0 | 61.9 | 143.4 |
| WebKit 平铺 | 3,000 | 50 | 3,007 | 214.8 | 63.3 | 271.4 |
| WebKit 表格 | 3,000 | 50 | 139 | 23.5 | 61.8 | 80.4 |

- 点击确认包含命中检查、`Computer.click(at=...)` 返回和接收方回执。整轮直接计时，含 Python 选点。
  下一页的 AX 内容在下一次读取时验证。回执证明处理函数已触发，未等待画面合成或应用异步业务完成。
- 两组 600 按钮的测试各另做 100 次 `Computer.press_key("n")`，确认 P95 分别为 58.0 和 54.4 ms。
  读取和点击不含模型推理、截图、OCR、SDK 完整树渲染或应用切换。
- 在更早一轮，600 按钮原生和网页、3,000 按钮表格整轮 P95 分别是 78.9、105.8、79.7 ms。
  最后一次复测中，600 按钮网页有 1 次读取超过 100 ms。P95 达标仍允许长尾。
- 原版驱动的两次早期对照被中止。一次首击预期编号 7，实际为 13。另一次编号正确，回执时光标偏移
  9 × 18 点。引入驱动预热、固定测试窗口并分开启动后完整对照通过，偏移原因尚未确定。
  中止组不计入上表，不能推断零误点。

## 影响延迟的三个因素

1. **访问范围。** 每个节点批量读取角色、标题、描述、值、启用态、位置、尺寸、子节点和子角色。按层最多
   4 路并发，不查询动作或可写性。先尝试 `AXVisibleChildren`，大列表先查几何，跳过已知屏外叶节点。
   取不到可见范围时，平铺列表仍需逐项查询。测试上限为 10,000 个节点，达到上限时标记不完整。
2. **表格重复路径。** 同一张表的列也能到达屏外行的单元格。实测 `AXVisibleRows` 能给出 10 行，
   而列仍给出全部行。使用有效的可见行集合并排除重复的行列入口后，访问量从 6,515 降至 139，
   读取 P95 从 809.9 降至 23.5 ms。仅验证了测试表格，合并单元格、独立列控件和表头覆盖仍需验证。
3. **鼠标反馈与时序。** 全局鼠标已指示位置。WebKit 600 按钮、短点击时序下，开启额外的虚拟光标时
   60 次点击确认 P95 为 457.5 ms。关闭后两次各 100 次为 57.1 和 59.7 ms。长尾时采样看到驱动主线程
   等待窗口事务提交。关闭虚拟光标的原版驱动在原生与网页上的确认 P95 为 95.9 和 101.2 ms。
   临时补丁将全局屏幕坐标左键单击的三个等待从 15、15、25 ms 改为 4、4、8 ms，保留两次移动、
   按下、配对释放及释放后的 30 ms 等待。悬停展开、双击、拖动及取消清理未做专项验收。

## 复现

在仓库根目录、已有可编辑安装的 macOS 开发环境中执行。需要辅助功能和全局输入权限。
下列命令只在临时目录构建驱动副本。

```sh
probe=tests/manual/macos_fast_foreground
work=$(mktemp -d)
swiftc -O -parse-as-library "$probe/Reader.swift" "$probe/HitRead.swift" -o "$work/read"
swiftc -O "$probe/Fixture.swift" -o "$work/fixture"
mkdir "$work/driver"
cp -R os_adapter/macos/Package.swift os_adapter/macos/Sources os_adapter/macos/Tests "$work/driver/"
/usr/bin/patch -d "$work/driver" -p1 < "$probe/short-click.patch"
swift build --package-path "$work/driver" -c release
driver="$work/driver/.build/release/computer-use-driver"
```

`front` 只读取当前前台窗口，不激活应用。可以在 3 秒内切换到要测的窗口。
输出保留耗时和计数，不写窗口文本。

```sh
sleep 3 && .venv/bin/python "$probe/bench.py" front --bin "$work" --output "$work/front.json"
```

其余模式会创建临时前台窗口，真实移动系统鼠标、点击和按键。运行时请暂停手动操作。
焦点和命中检查无法锁定系统后续事件的接收者。

```sh
COMPUTER_USE_POINTER=0 .venv/bin/python "$probe/bench.py" native --bin "$work" --driver "$driver" \
  --samples 100 --keys 100 --output "$work/native.json"
COMPUTER_USE_POINTER=0 .venv/bin/python "$probe/bench.py" web --bin "$work" --driver "$driver" \
  --samples 100 --keys 100 --output "$work/web.json"
COMPUTER_USE_POINTER=0 .venv/bin/python "$probe/bench.py" table --bin "$work" --driver "$driver" \
  --samples 50 --keys 0 --pages 50 --output "$work/table.json"
```

用 `--all-rows` 复测表格的完整行列入口，用 `--pages 50` 复测长平铺页面。`--workers 1` 可对比串行读取。
默认先调用 `list_apps()` 预热，`--cold` 将驱动首次启动计入第一次输入。将 `--driver` 指向未打补丁的
Release 可执行文件可复测原版输入。`COMPUTER_USE_POINTER=1` 打开虚拟光标。

## 屏幕坐标命中实验

[Apple 的 AXUIElementCopyElementAtPosition](https://developer.apple.com/documentation/applicationservices/1462077-axuielementcopyelementatposition?language=objc)
按窗口层级查询指定屏幕位置。系统级查询可以直接传入任意点，无需移动鼠标。项目已有
[坐标查询](../../../os_adapter/macos/Sources/Control/NativeInputWindowQuery.swift)和
[沿父链补充窗口内容](../../../os_adapter/macos/Sources/Read/NativeWindowContentBranch.swift)。
本次只在 [HitRead.swift](HitRead.swift) 验证空间采样。测试窗口自行翻页，全程没有发送鼠标或键盘事件。

### 知道位置和发现全部控件是两种任务

- `point` 查询一个指定坐标。计时含前台窗口检查、命中、读取角色与文字等属性和 Python 解码。
- `grid` 从窗口中心寻找所在的滚动区，找不到则使用窗口。每隔 32 点查询一次。仅靠增加采样密度开销很高。
- `nearby` 在同一区域采样 4 × 4 个点。按父节点合并查询，获取同级引用，在每个命中项的前后各展开至多
  12 个节点。与视口相交的候选再查一次中心点。保留直接命中的实际位置，未命中中心的候选单独记录。
- `refine` 根据已确认的矩形估算横纵间隙，最多再查 64 个点。滚动条保留在输出中，不参与内容间距计算。
- `adaptive` 在缺少内容锚点、只命中覆盖视口的容器时，按垂直位置寻找几组相邻元素。
  排列顺序仅作猜测。所有点采样结果都标记 `incomplete`。没有命中不能证明元素不存在、被完全遮挡或无法操作。

### 测试结果

每组有 3,000 个按钮，视口 624 × 400 点，每次可见 60 个。每个布局测 50 页，包括最后一页回到第一页。
`point` 使用夹具提供的已知位置，其他模式只知道目标进程，不使用按钮坐标、编号或行列数。独立核对每页有实际
命中点的按钮 ID 集合。未确认的几何候选不计入匹配。以下为最后一轮常驻进程下的 P95，单位为毫秒。

| 布局 | 单点查询 | 空间采样与补查 | 每页 ID 集合完全匹配 |
|---|---:|---:|---:|
| WebKit 平铺 | 1.74 | 40.69 | 50 / 50 |
| 三分之一为 14 × 14 点按钮 | 3.04 | 48.42 | 50 / 50 |
| 全部为 14 × 14 点按钮 | 3.47 | 62.27 | 50 / 50 |
| 页面按行显示，AX 子节点按列排列 | 3.07 | 45.24 | 50 / 50 |
| 固定按钮遮住第一个按钮 | 3.29 | 40.57 | 50 / 50 |
| WebKit 表格 | 3.31 | 32.47 | 50 / 50 |
| AppKit 平铺 | 9.75 | 106.86 | 50 / 50 |

平铺网页每页仍取回 3,000 个同级引用，通常只给 84 个对象读取详细属性。固定覆盖测试中，
每页有一个被盖住的候选缺少命中证据。先前的对照组中，32 点网格在混合小按钮页面只找到
2,500 / 3,000 个按钮，P95 为 235.5 ms。只扩展同级节点在按列排列的页面只找到 1,990 / 3,000 个。
全小按钮和表格的早期补查在滚动条出现时各漏了一页。四页循环两遍的用例在修正前均失败，修正后通过。
新打开的 WebKit 测试窗口首次点查曾返回 `kAXErrorNotImplemented`。测试单列初始化阶段，
首个成功点查后进入测量，正式样本不重试。

**真实窗口的覆盖显著低于规则夹具。** [hit_audit.py](hit_audit.py) 在读取前后取角色、标签和中心点稳定的
按钮、弹出按钮、链接、单选框、复选框和文本框，宽高至少 8 点。逐个查询中心，要求角色与标签匹配且命中矩形覆盖
该点。下面将这批已确认控件与一次空间采样的结果比较。每个应用仅取一个窗口，不能据此估计全部可见元素的召回率。

| 应用 | 稳定候选 | 单点确认 | 空间采样找回 | 单点查询 P95，ms |
|---|---:|---:|---:|---:|
| Finder | 12 | 12 | 0 | 3.53 |
| VS Code | 49 | 20 | 7 | 2.65 |
| Chrome | 72 | 39 | 7 | 1.90 |

当前采样集中在窗口中心所属的滚动区，其他面板、工具栏和未被采到的分支可能整块遗漏。实际 SDK 宜先保留
窗口结构与各滚动区，优先用可见行等有明确范围的信息，再为大分支补充空间查询。单点确认只说明该时刻该位置
报告的 AX 对象，子控件命中、无障碍信息不完整和后续布局变化都需要单独处理。

### 复测

沿用上面的编译命令。`hit_audit.py` 只读取当前前台窗口。其余命令使用独立测试窗口并自行翻页。

```sh
sleep 3 && .venv/bin/python "$probe/hit_audit.py" --bin "$work"
for layout in tiny table; do
  .venv/bin/python "$probe/hit_bench.py" "$layout" --bin "$work" --pages 4 --samples 8 \
    --modes point adaptive --require-complete
done
for layout in web small tiny columns covered table native; do
  .venv/bin/python "$probe/hit_bench.py" "$layout" --bin "$work" --pages 50 --samples 50 \
    --modes point adaptive --output "$work/hits-$layout.json"
done
```

`--modes point grid nearby refine` 可复测各阶段。`--require-complete` 仅用于已知正确答案的夹具。
