# Build Computer Use from source on Windows

[Other platforms](../build-from-source.en.md) | [简体中文](windows.md)

Build on Windows x64 to produce a wheel containing the Windows driver and the Rust accessibility read extension.

## 1. Prepare the build environment

- Use Windows 10 version 1903 (build 18362) or later, or Windows 11. The driver needs .NET Framework 4.8 or 4.8.1 and its 64-bit C# compiler. [Microsoft system requirements](https://learn.microsoft.com/en-us/dotnet/framework/get-started/system-requirements)
- In Visual Studio Build Tools, install the Desktop development with C++ workload, including the x64 MSVC tools and Windows SDK. [Visual Studio Build Tools](https://visualstudio.microsoft.com/downloads/#build-tools-for-visual-studio)
- Install Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), and [Rustup](https://rustup.rs/). Use the `x86_64-pc-windows-msvc` Rustup host. The build selects the version in [`rust-toolchain.toml`](../../computer_use_engine/interaction/read/accessibility/rust-toolchain.toml) and installs it if needed. Your global Rust default stays the same.
- These steps use standard x64 CPython 3.12. The SDK and MCP support 3.11–3.15, and DeepAgent supports 3.11–3.13. Use the same Python minor version to build and install the wheel.

Open Visual Studio's **x64 Developer PowerShell** and check the tools. `Test-Path` should print `True`.

```powershell
git --version
uv --version
rustup show
Get-Command link.exe
Test-Path "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
uv python install 3.12
```

## 2. Build the wheel

Run the commands in the same x64 Developer PowerShell. The first build downloads dependencies and pinned Unicode data. If you already cloned the repository, start at `uv venv` in its root directory.

```powershell
git clone https://gitcode.com/openJiuwen/computer-use.git
Set-Location computer-use
uv venv --python 3.12 .build\venv
uv pip install --python .build\venv --group build -r pyproject.toml
uv run --no-project --python .build\venv python -m build --wheel --no-isolation
```

Find the wheel in `dist`. For CPython 3.12, the complete wheel ends in `cp312-cp312-win_amd64.whl`. A failed native build can still produce an installable wheel with limited functionality. If the log reports `native_build_failed`, see [Troubleshooting](#troubleshooting).

## 3. Install the wheel

In the repository root, replace `<wheel>` with the filename from step 2, including `.whl`. Then create a runtime environment outside the checkout.

```powershell
$wheel = Join-Path $PWD 'dist\<wheel>'
New-Item -ItemType Directory -Force ..\computer-use-runtime | Out-Null
Set-Location ..\computer-use-runtime
uv venv --python 3.12
uv pip install --python .venv "$wheel"
```

For [MCP](../mcp.en.md), replace `"$wheel"` in the install command with `"${wheel}[mcp]"`. For [DeepAgent](../deepagent.en.md), use `"${wheel}[agent]"`.

## 4. Verify desktop access

Open PowerShell in the target user's logged-in, unlocked desktop, and enter the runtime directory. The permission check should report `"ready":true`.

```powershell
.\.venv\Scripts\computer-use-permissions.exe
```

Open an app with a window, such as Notepad. The first command lists running apps. Replace `APP_ID` in the second with an ID from the list. Expect controls or text from the window and a nonzero screenshot byte count.

```powershell
.\.venv\Scripts\python.exe -c "from computer_use import Computer; print([(a.id, a.display_name) for a in Computer().list_apps() if a.is_running])"
.\.venv\Scripts\python.exe -c "from computer_use import Computer; o = Computer().app('APP_ID').read(view='both'); print(o.text); print(len(o.screenshot or b''))"
```

To recognize screenshot text with `app.read(visual="auto")`, install the OCR feature for the desired language under Settings → Time & language → Language & region → Language features.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `link.exe` is missing or the linker reports an error | Check that the x64 MSVC tools and Windows SDK are installed. Retry in x64 Developer PowerShell. |
| `csc.exe` is missing or the driver build fails | Check the .NET Framework and its 64-bit compiler from step 1. If the build log reports missing WinRT metadata, check the Windows version. |
| `Rust accessibility engine unavailable (native_build_failed)` | Read the Rustup or Cargo error above the warning. Check downloads, the MSVC toolchain, and the x64 Python architecture. |
| The permission check returns `"ready":false` | Use `desktopState` to check the target desktop. Unlock it, handle any Windows security prompts on screen, and retry. |

If the wheel installs but reports an unavailable native component, check the installed package.

```powershell
.\.venv\Scripts\python.exe -c "from computer_use.paths import installed_backend_unavailable_reason; print(installed_backend_unavailable_reason())"
```

The check prints `None` when the native components are available. For `native_build_failed`, read the error above the warning in the build log and rebuild. To reinstall a wheel with the same version, add `--reinstall-package openjiuwen-computeruse` to the install command in step 3.

## Local development

Use an editable install from the repository root. Add `--extra mcp` or `--extra agent` to `uv sync` as needed.

```powershell
uv sync --python 3.12 --no-dev
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

- After editing Python code, restart the host. Rerun `uv sync` if dependencies or entry points change.
- After editing Rust code or changing the Python minor version, add `--reinstall-package openjiuwen-computeruse` to the original `uv sync` command and restart the host.
- After editing the C# driver, rerun `computer-use-build` and restart the host.
