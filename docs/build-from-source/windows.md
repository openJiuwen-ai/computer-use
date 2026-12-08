# 在 Windows 上从源码构建 Computer Use

[其他平台](../build-from-source.md) | [English](windows.en.md)

在 Windows x64 上构建包含 Windows 驱动和 Rust 无障碍读取扩展的 wheel。

## 1. 准备环境

- 使用 Windows 10 1903（Build 18362）或以上版本，或 Windows 11。驱动使用 .NET Framework 4.8 或 4.8.1 及系统自带的 64 位 C# 编译器。[Microsoft 系统要求](https://learn.microsoft.com/en-us/dotnet/framework/get-started/system-requirements)
- 在 Visual Studio Build Tools 中安装「使用 C++ 的桌面开发」工作负载，包含 x64 MSVC 工具和 Windows SDK。[Visual Studio Build Tools](https://visualstudio.microsoft.com/downloads/#build-tools-for-visual-studio)
- 安装 Git、[uv](https://docs.astral.sh/uv/getting-started/installation/) 和 [Rustup](https://rustup.rs/)。使用 Rustup 的 `x86_64-pc-windows-msvc` 主机工具链，构建按 [`rust-toolchain.toml`](../../computer_use_engine/interaction/read/accessibility/rust-toolchain.toml) 选择版本，缺少时自动安装。日常使用的全局 Rust 版本保持原设置。
- 下文使用 x64 标准 CPython 3.12。SDK 和 MCP 支持 3.11–3.15，DeepAgent 支持 3.11–3.13。同一平台和架构的 `cp311-abi3` wheel 可用于 SDK 和 MCP 支持的标准版 CPython。

打开 Visual Studio 的 **x64 Developer PowerShell**，检查命令和编译器。`Test-Path` 应输出 `True`。

```powershell
git --version
uv --version
rustup show
Get-Command link.exe
Test-Path "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
uv python install 3.12
```

## 2. 构建 wheel

在同一个 x64 Developer PowerShell 中执行。首次构建需要联网下载依赖和固定版本的 Unicode 数据。已克隆仓库时，在仓库根目录从 `uv venv` 开始。

```powershell
git clone https://gitcode.com/openJiuwen/computer-use.git
Set-Location computer-use
uv venv --python 3.12 .build\venv
uv pip install --python .build\venv --group build -r pyproject.toml
uv run --no-project --python .build\venv python -m build --wheel --no-isolation
```

产物在 `dist`。完整 wheel 文件名以 `cp311-abi3-win_amd64.whl` 结尾。原生组件构建失败时仍可能生成可安装的降级 wheel。遇到 `native_build_failed` 时按[常见故障](#常见故障)排查。

## 3. 安装 wheel

在仓库根目录把 `<wheel>` 换成第 2 步实际生成的文件名（含 `.whl`）。随后在仓库外创建运行环境。

```powershell
$wheel = Join-Path $PWD 'dist\<wheel>'
New-Item -ItemType Directory -Force ..\computer-use-runtime | Out-Null
Set-Location ..\computer-use-runtime
uv venv --python 3.12
uv pip install --python .venv "$wheel"
```

接入 [MCP](../mcp.md) 时把安装命令中的 `"$wheel"` 换成 `"${wheel}[mcp]"`。使用 [DeepAgent](../deepagent.md) 时选 `"${wheel}[agent]"`。

## 4. 验证桌面访问

在目标用户已登录、解锁的 Windows 桌面中打开 PowerShell，进入运行目录。权限检查应返回 `"ready":true`。

```powershell
.\.venv\Scripts\computer-use-permissions.exe
```

打开一个有窗口的应用，例如记事本。先列出运行中的应用，再用输出中的应用 ID 替换 `APP_ID`。第二条命令应输出窗口里的控件或文字，以及非零截图字节数。

```powershell
.\.venv\Scripts\python.exe -c "from computer_use import Computer; print([(a.id, a.display_name) for a in Computer().list_apps() if a.is_running])"
.\.venv\Scripts\python.exe -c "from computer_use import Computer; o = Computer().app('APP_ID').read(view='both'); print(o.text); print(len(o.screenshot or b''))"
```

如果要用 `app.read(visual="auto")` 识别截图文字，在「设置 → 时间和语言 → 语言和区域 → 语言功能」为所需语言安装 Windows OCR。

## 常见故障

| 现象 | 处理 |
| --- | --- |
| 找不到 `link.exe`，或链接器报错 | 确认已安装 x64 MSVC 工具和 Windows SDK，并在 x64 Developer PowerShell 中重试。 |
| 找不到 `csc.exe`，或提示驱动构建失败 | 检查第 1 步的 .NET Framework 和 64 位编译器。若日志还报告缺少 WinRT 元数据，检查 Windows 版本。 |
| `Rust accessibility engine unavailable (native_build_failed)` | 查看警告前的 Rustup 或 Cargo 错误。检查下载和 MSVC 工具链，以及 Python 是否为 x64。 |
| 权限检查返回 `"ready":false` | 根据 `desktopState` 检查目标桌面是否已解锁，并处理屏幕上的 Windows 安全提示后重试。 |

如果已安装的 wheel 提示原生组件不可用，用以下命令查询包内记录的状态。

```powershell
.\.venv\Scripts\python.exe -c "from computer_use.paths import installed_backend_unavailable_reason; print(installed_backend_unavailable_reason())"
```

原生组件可用时输出 `None`。若返回 `native_build_failed`，查看第 2 步构建日志中警告前的原因，修复后重建。在第 3 步的安装命令中加上 `--reinstall-package openjiuwen-computeruse` 可重装同一版本的 wheel。

## 本地开发

在仓库根目录用 editable 安装调试源码。按需在 `uv sync` 后加 `--extra mcp` 或 `--extra agent`。

```powershell
uv sync --python 3.12 --no-dev
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

- 修改 Python 后重启宿主。修改依赖或入口时重跑 `uv sync`。
- 修改 Rust 后，给原 `uv sync` 命令加 `--reinstall-package openjiuwen-computeruse`，再重启宿主。
- 修改 C# 驱动后重跑 `computer-use-build`，再重启宿主。
