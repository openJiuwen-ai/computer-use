<div align="center">

**Computer Use · openJiuwen**

<h1>Your agent has a plan.<br> Give it a desktop.</h1>

openJiuwen's cross-platform desktop companion.<br>
Read the screen. Use the app. Check the result.

[**Get started →**](#get-started) &nbsp; · &nbsp; [MCP](docs/mcp.en.md) &nbsp; · &nbsp; [DeepAgent](docs/deepagent.en.md) &nbsp; · &nbsp; [简体中文](README_CN.md)

| Baba Is You · Puzzle gameplay | Blender · Scene editing |
| :---: | :---: |
| ![Selected Baba Is You gameplay frames: moving, pushing rocks, navigating obstacles, and reaching the victory screen.](docs/assets/baba-is-you-preview.gif) | [![Blender highlights: shaping the pedestal, setting the sphere's material, and rotating the orbital ring.](docs/assets/jiuwen-cua-blender-preview.gif)](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |
| [Reach the flag](docs/assets/baba-is-you-preview.gif) | [View or download the full demo ↗](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |

<sub>Both are edited demos; playback length does not represent actual task duration.</sub>

**macOS · Windows · Linux**

</div>

## Introduction

Your model chooses the next move. **The control engine carries it out on the desktop.**

**Read.** Get an app's accessibility tree and screenshots. Use control names, observed references, or points from the image.

**Act.** Click, type, scroll, and drag through `Computer → App → Element`. On macOS, App / Element operations prefer background or directed input to reduce foreground interference.

**Check.** Keep the action receipt, then read the interface again. Input being dispatched and a task being complete are different things.

## Get started

### For your agent

Send the appropriate prompt to a coding agent that can edit your project and run commands:

**Connect over MCP:**

```text
Read https://gitcode.com/openJiuwen/computer-use/blob/main/docs/mcp.en.md, follow its instructions to build and install Computer Use from source, connect it to the agent I am using over MCP, and verify the integration.
```

**Integrate DeepAgent:**

```text
Read https://gitcode.com/openJiuwen/computer-use/blob/main/docs/deepagent.en.md, follow its instructions to build and install Computer Use from source, integrate Computer Use DeepAgent into this project, and verify the integration.
```

### For you

| Bring your… | Use | Start here |
| :--- | :--- | :--- |
| MCP-compatible agent | **MCP** | [Connect desktop tools](docs/mcp.en.md#3-connect-your-agent) |
| Python code | **SDK** | The complete example below; [full reference](computer_use_engine/__init__.pyi) |
| openJiuwen application | **DeepAgent** | [Integrate with your app](docs/deepagent.en.md) |

**Start with MCP.** Run it on the computer you want to operate, with a logged-in, unlocked graphical desktop. Prepare your platform's toolchain and dependencies with the [build guide](docs/build-from-source.en.md), then:

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra mcp
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

<details>
<summary><strong>Connect your MCP client</strong></summary>

For clients that accept `mcpServers`, add:

```json
{
  "mcpServers": {
    "computer-use": {
      "command": "/absolute/path/to/computer-use/.venv/bin/computer-use-mcp",
      "args": [],
      "env": { "PYTHONSAFEPATH": "1" }
    }
  }
}
```

Replace `command` with the executable's absolute path in your checkout. On Windows, use `C:/absolute/path/to/computer-use/.venv/Scripts/computer-use-mcp.exe`. Enable the connector and reconnect MCP. Your client should discover `computer_use` and `computer_use_reset`; both your client and model must support image input to use screenshots. [Full setup guide →](docs/mcp.en.md#3-connect-your-agent)

</details>

Then give your agent its first look:

> Use computer_use to list the running apps, then inspect the app window I specify.

For DeepAgent, install with `--extra agent` instead of `--extra mcp`, then [configure your model](docs/deepagent.en.md). Its CLI can also take tasks directly.

<details>
<summary><strong>Platform support and runtime requirements</strong></summary>

| Platform | Requirements |
| --- | --- |
| macOS | macOS 14.0+, Apple silicon or Intel. Accessibility permission is required to read and control apps; Screen Recording permission is required for screenshots. |
| Windows | Windows 10 version 1903 / Build 18362+ or Windows 11, x64. Requires .NET Framework 4.8 or 4.8.1. |
| Linux | glibc, x86_64 or ARM64. Requires PyGObject, AT-SPI 2, the graphical session's D-Bus, and X11 / xkbcommon. Screenshots and simulated mouse and keyboard input require X11. On Wayland, Computer Use can read accessibility trees and perform the accessibility actions exposed by apps. |

ComputerUseEngine and MCP support standard CPython 3.11–3.15; DeepAgent supports 3.11–3.13. The Linux driver also needs a system Python 3.11+ that can load PyGObject. Debian 13's AT-SPI has been verified; Debian 12's version can time out during app enumeration. Prebuilt wheels must match the operating system, architecture, and applicable glibc requirements. See the [platform build guides](docs/build-from-source.en.md).

On macOS, Windows and Linux X11, a softly lit paper plane marks the agent’s actions. Clicks, holds, drags and scrolling have distinct cues. Text entry can show an I-beam. The driver never waits for the separate display process, and the system cursor stays unchanged. Set `COMPUTER_USE_POINTER=0` before starting the driver to hide the marker. See [pointer states and platform limits (Chinese)](docs/agent-pointer.md) and [Linux display dependencies](docs/build-from-source/linux.en.md).

</details>

<details>
<summary><strong>Run the complete Python example</strong></summary>

After installing above, save this as `try_desktop.py` and run `uv run --python 3.12 --no-sync python try_desktop.py`. Choose an app and a control from the printed observations.

```python
from computer_use import Computer

with Computer() as computer:
    for item in computer.list_apps():
        print(item.id, item.display_name)

    app = computer.app(int(input("App ID: ")))
    print(app.read().text)

    target = int(input("Element ref: "))
    result = app.element(target).click()
    print(result.status)
    print(app.read().text)
```

For screenshots, use `app.read(view="both")`. MCP delivers text, images, and action receipts to the agent. Games and custom-drawn canvases can use [screenshot coordinates and global input](docs/mcp.en.md#4-interface-reference).

</details>

## Inside Computer Use

MCP and DeepAgent connect your agent to ComputerUseEngine. Python can call it directly. Native drivers carry the operation into macOS, Windows, and Linux.

![Architecture: external agents and DeepAgent connect through MCP; Python applications call ComputerUseEngine directly. Native platform drivers operate desktop apps.](docs/assets/computer-use-engine-architecture.png)

<details>
<summary><strong>Find your way around the code</strong></summary>

| Directory | What lives here |
| :--- | :--- |
| [`computer_use_engine/`](computer_use_engine) | ComputerUseEngine: observations, target resolution, and execution |
| [`os_adapter/`](os_adapter) | Native platform drivers and resources |
| [`interface_adapter/mcp/`](interface_adapter/mcp) | MCP tools, persistent Python sessions, and result delivery |
| [`computer_use_agent/`](computer_use_agent) | DeepAgent assembly, model configuration, and CLI |
| [`tests/`](tests) · [`scripts/`](scripts) | Verification, builds, and platform setup |

</details>

MCP returns text diffs by default to reduce repeated context. To discover, write, and verify reusable application methods, call `computer.document("compile")`. Operation logs are kept in `~/.computer-use/logs`.

[Build & install](docs/build-from-source.en.md) · [MCP guide](docs/mcp.en.md) · [DeepAgent guide](docs/deepagent.en.md) · [Packaging](PACKAGING.md)

## Feature tree

- [ ] TODO: Add the feature tree.

## Contributing

Issues and pull requests are welcome. Before submitting, please make sure that:

1. Native driver changes come with instructions that build cleanly on a local machine.
2. Engine-layer changes introduce no dependency on any agent framework.
3. New behavior is covered by unit tests or a reproducible probe script.

See [AGENTS.md](AGENTS.md) for project guidelines.

## License

This project is licensed under [Apache License 2.0](LICENSE).

This product serves solely as a workflow orchestration tool and does not embed any AI model capabilities. When users integrate AI models for specific business scenarios, they shall bear full responsibility for compliance obligations under the EU AI Act and other relevant regulatory frameworks.
