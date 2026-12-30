# 开发打包

从源码生成、安装和验证单个平台的 wheel，请按[源码构建指南](docs/build-from-source.md)操作。若还需生成源码发行包（sdist），在该指南第 2 步的最后一条命令中省略 `--wheel`。

wheel 必须包含平台驱动和 Rust 读引擎。任一组件构建失败时，构建命令以错误退出，日志会报告原因和构建环境。

正式发布使用经过校验的驱动和 Rust 制品。wheel 包含使用 CPython 3.11 稳定 ABI 的无障碍读取扩展。同一个平台和架构的 `cp311-abi3` wheel 支持标准版 CPython 3.11–3.15。

如需分开构建和组包，在每个目标主机上分别构建驱动和一份读引擎制品。将两类制品放入同一目录后，在组包主机运行组包命令。例如：

```bash
uv run --no-dev --group build python scripts/distribution.py backend
uv run --python 3.11 --no-project python scripts/sdk_native.py build --output .artifacts/backends
uv run --no-dev --group build python scripts/distribution.py wheels \
  --backend-dir /absolute/path/to/artifacts
```

后端制品默认生成在 `.artifacts/backends/`，wheel 默认输出到 `dist/`。
默认组装 macOS ARM64、Windows x64、Linux x86_64。可用 `--target` 指定单个平台。
如果下载的制品有外层 ZIP，先解包并将里面的 `backend-*.zip` 和 `sdk-native-*.zip` 放入制品目录。
组包校验制品的目标平台、协议、源码指纹和 Python ABI。

读引擎构建时使用固定版本的 Unicode 数据生成字符查找表。首次构建会下载并缓存 Unicode 数据及其许可，以及两份 Rust 工具链依赖的声明。
读引擎制品与最终 wheel 都携带生成的 `THIRD_PARTY_LICENSES.txt`，组包主机无需重新获取这些依赖。

## macOS 官方发布签名

在项目的 Mac 发布机上，将组织的 **Developer ID Application** 证书及私钥配置在构建账号的钥匙串。
将官方 Apple Team ID 配置为 CI 变量 `APPLE_TEAM_ID`，将该证书的指纹配置为
`CUA_MACOS_SIGN_IDENTITY`。私钥由发布机保管。下例生成并验证 ARM64 的 `cp311-abi3` wheel。

```sh
: "${APPLE_TEAM_ID:?Set the official Apple Developer Team ID}"
: "${CUA_MACOS_SIGN_IDENTITY:?Set the Developer ID Application signing identity}"
export CUA_MACOS_SIGN_IDENTITY
uv run --no-dev --group build python scripts/distribution.py backend \
  --target macos-arm64 --macos-release-team "$APPLE_TEAM_ID"
uv run --python 3.11 --no-project python scripts/sdk_native.py build --output .artifacts/backends
uv run --no-dev --group build python scripts/distribution.py wheels \
  --target macos-arm64 --python-tag cp311 --backend-dir .artifacts/backends \
  --macos-release-team "$APPLE_TEAM_ID" --output dist/macos-release
```

原生构建先签好 `Jiuwen CUA.app`，启用 hardened runtime 和安全时间戳，再生成后端文件哈希。
组包在 Mac 上取出最终 wheel 内的 App，校验签名完整性、标识 `com.openjiuwen.cua`、
Developer ID Application 证书类型和预期 Team ID。验证通过才将新 wheel 移入输出目录。
云构建入口可用环境变量 `CUA_MACOS_RELEASE_TEAM_ID` 指定相同的发布校验。

如果 wheel 在其他系统组装，将生成的候选 wheel 交给 Mac 发布步骤，针对待上传的同一批文件运行：

```sh
python3 scripts/macos_signing.py --team-id "${APPLE_TEAM_ID:?}" dist/macos-release/*macosx*.whl
```

发布任务只在该命令成功后上传已验文件。首次发布和更换签名团队时，另在一台测试 Mac 上安装 wheel，
授予辅助功能和录屏权限，并以一次窗口元素读取和一次截图验证实际使用效果。

## 桌面助手安装包

两端从本次构建的本机 wheel 安装 `[desktop,agent]`，编译 wheel 自带的 TypeScript，按 npm 锁定版本校验 Electron 发行包的 SHA-256。安装包自带 Python、驱动、语音解码库、`keyring`、原版 ComputerUseAgent、MCP 和界面运行时。用户无需安装 Python、Node 或编译器。桌面安装包默认内置 SenseVoice Small INT8 权重和词表（未压缩约 240 MB），首次听写可离线加载。SDK wheel 和源码发行包不含模型权重。

启动器通过 `openjiuwen-cua --async-agent` 打开[桌面助手](computer_use_agent/async_agent/README.md#桌面助手)，默认使用前台模式。切换到后台操作时才加载原版 Agent 并使用禁止全局输入的本地 MCP。模型沿用配置文件顶层 `models` 和系统凭据库，可在悬浮窗中配置并测试连接。原生 Realtime 仍按[完整安装说明](README_CN.md#传统-agent-与原生实时模式)配置 `live` 并运行 `openjiuwen-cua --legacy`。

构建脚本使用 [Python 发行依赖约束](scripts/desktop_constraints.txt)，只安装二进制 wheel。组装时用内置 Python 的 `-I -B` 模式检查默认入口未加载原版 Agent、后台 Agent 能创建并从 MCP 子进程列出桌面工具，再由执行进程回报解释器的隔离和字节码设置。此检查不调用模型或操作桌面。发布前另行实测两种模式和切换。

更新约束时，分别为 `aarch64-apple-darwin`、`x86_64-apple-darwin`、`x86_64-pc-windows-msvc` 运行以下命令。合并相同的版本，对版本有差异的依赖保留平台条件，随后重跑三端构建检查。

```sh
MACOSX_DEPLOYMENT_TARGET=14.0 uv pip compile pyproject.toml --extra desktop --extra agent \
  --python-version 3.12 --python-platform "$TARGET" --only-binary :all: --no-header --no-annotate
```

在干净工作区按上面的步骤准备 wheel，使用 Python 3.12、Pillow、uv、Node.js 22.12+ 和 npm 运行构建。Electron 的平台归档与 [package.json](computer_use_agent/cli/desktop/package.json) 中的版本对应。运行脚本时使用完整 wheel 文件路径。同名输出已存在会退出。

### 构建机上的听写模型

新电脑无需先启动客户端或准备个人听写缓存。macOS 和 Windows 共用以下规则。

- **首次联网打包**时，脚本从 sherpa-onnx 的 GitHub Release 下载官方模型，失败后尝试备用镜像。试解码成功后，模型按版本存入 `~/.computer-use/build/voice/`。脚本不会读取个人听写缓存。
- **重复打包**时，脚本优先复用该版本的构建缓存。文件缺失或试解码失败时会重新下载。缓存目录无法写入时，本次仍可使用已下载并通过校验的模型。CI 可设置环境变量 `CUA_SENSEVOICE_CACHE_DIR` 指定缓存根目录，并在构建任务间保留该目录。
- **首次离线打包或使用自备模型**时，在下方命令后追加 `--sensevoice-dir "/path/to/sensevoice"`。指定目录优先，跳过模型下载和构建缓存。目录中需有 `model.int8.onnx` 或 `model.onnx`，以及配套的 `tokens.txt`。两种权重都存在时优先选用 `model.int8.onnx`。

脚本只将选中的权重、词表和[开源声明](OPEN_SOURCE_SOFTWARE_NOTICE.md)放入安装包内的 `computer_use_agent/voice/sensevoice/` 目录。包内权重统一命名为 `model.onnx`，内容不变。打包时使用包内 Python 和 sherpa-onnx 试加载并解码一秒静音。校验失败会终止构建。自备模型无需匹配官方文件摘要，分发时请核对模型的许可和署名。

离线环境中，若没有可用的构建缓存或显式指定的模型，脚本会停止并提示使用 `--sensevoice-dir`。整个安装包离线构建还需预先准备 Python 和 Electron 发行包、项目 wheel 以及 uv 和 npm 依赖。

验收时使用无听写缓存、未设置 `asr.model_dir` 的新用户环境，断网打开「更多操作 → 设置 → 语音识别」，确认显示「当前 · 内置模型」并重新校验。再用普通模式验证本机听写。

### macOS 14 及以上

使用 Xcode 26 或更高版本、Developer ID Application 证书及干净的、可重定位的 python-build-standalone CPython 3.12。构建机器的 Node.js 安装目录需包含 `include/node/node_api.h`。脚本使用本地头文件编译并签名 `ui/dist/glass.node`。在 macOS 26 及以上，悬浮窗使用系统玻璃材质。较早版本使用半透明面板，开启高对比度或减少透明度时使用实色面板。各架构单独准备对应的 Python 和 SDK wheel。SwiftPM 按构建解释器架构生成 SDK 驱动，组装时再次核对架构。用已签名且完成发布校验的驱动制品。

```bash
export CUA_MACOS_SIGN_IDENTITY="<Developer ID Application fingerprint>"
python scripts/desktop_macos.py --arch arm64 --python "$ARM_PYTHON" \
  --wheel "$ARM_WHEEL" --electron electron-v44.7.0-darwin-arm64.zip --output dist
python scripts/desktop_macos.py --arch x86_64 --python "$INTEL_PYTHON" \
  --wheel "$INTEL_WHEEL" --electron electron-v44.7.0-darwin-x64.zip --output dist
```

脚本签名并验证应用和磁盘映像，不自动上传。公开分发按授权用 `xcrun notarytool submit` 提交签名的 DMG，获 Apple 接受后运行 `xcrun stapler staple` 和 `xcrun stapler validate`。挂载最终 DMG，将应用拖入 Applications，再检查签名、Gatekeeper 和实际启动。初次使用按面板引导为 Jiuwen CUA 开启辅助功能与屏幕录制。首次开麦时，另为 openJiuwen CUA 授予麦克风权限。

### Windows x64

在 Windows 10 1903 或更新的交互桌面上构建，准备 .NET Framework 4 的 x64 C# 编译器和 Inno Setup 6.4+。使用 Python 官方的 3.12.10 嵌入包。构建时通过 `python312._pth` 启用内置 `Lib/site-packages` 的 `pywin32.pth`，以支持 MCP 子进程管理。可用 `--iscc` 指定 Inno 编译器。

```powershell
python scripts/desktop_windows.py --wheel $Wheel --python python-3.12.10-embed-amd64.zip --electron electron-v44.7.0-win32-x64.zip --output dist
```

EXE 采用按用户安装，提供快捷方式和卸载入口。脚本本身不提供 Authenticode 签名。验证安装目录中的程序能在普通交互桌面上运行，核对前台输入、截图与 UIA 观察、语音和停止。可另跑[实际窗口测试](computer_use_agent/async_agent/README.md#windows-实机验收)。发布时记录签名状态和最终文件 SHA-256。
