<div align="center">

# Computer Use

**Your agent has a plan. Give it a desktop.**

openJiuwen's cross-platform desktop SDK and agent.<br>
Observe real interfaces, operate desktop apps, and return the results to your agent.

English · [简体中文](README_CN.md)

<a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-green.svg" alt="License" /></a>
<img src="https://img.shields.io/badge/python-3.11%2B-blue.svg" alt="Python" />
<img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey.svg" alt="Platform" />

[Connect your agent](docs/mcp.en.md) · [Use DeepAgent](docs/deepagent.en.md) · [Explore the SDK](computer_use_engine/__init__.pyi)

</div>

## From pushing rocks to building 3D scenes

Start with what happens on screen.

| Baba Is You · Reach the flag | Blender · Build a scene from basic shapes |
| :--- | :--- |
| ![Selected Baba Is You gameplay frames: moving, pushing rocks, navigating obstacles, and reaching the victory screen.](docs/assets/baba-is-you-preview.gif) | [![Blender highlights: shaping the pedestal, setting the sphere's material, and rotating the orbital ring.](docs/assets/jiuwen-cua-blender-preview.gif)](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |
| Three rocks block the path. Move, push, and find a way through until the screen says **CONGRATULATIONS!** | Shape a pedestal, add a sphere and an orbital ring, set materials and lighting, then save the project. [View or download the full demo ↗](docs/assets/jiuwen-cua-blender-demo.mp4?raw=1) |

<sub>Baba Is You: eight selected frames from 05:20 onward, cropped and assembled into a looping GIF. Blender: 16 seconds of highlights, retaining the video's speed-ups. Both are edited previews; playback length does not represent actual task duration.</sub>

## The model decides. The SDK carries out the operation.

Computer Use gives agents a `Computer → App → Element` interface: inspect apps and windows, locate targets through accessibility trees and screenshots, perform operations, and read the results. The model interprets the task and decides whether it is complete. The SDK resolves targets, dispatches input, and returns operation receipts.

| Your starting point | Integration | Get started |
| --- | --- | --- |
| An existing agent with MCP support | MCP exposes `computer_use(title, code)`, with Python variables retained across calls | [MCP guide](docs/mcp.en.md) |
| Direct control over observations and operations | A synchronous Python SDK for your own models, apps, or scripts | [SDK reference](docs/mcp.en.md#python-sdk) |
| An application built on openJiuwen | DeepAgent supports `invoke()`, `stream()`, and `Runner` integration | [DeepAgent guide](docs/deepagent.en.md) |

### The API in a few lines

Choose an app, read its interface, click an element by its observed reference, and check what changed. After installing below, save this example as `try_desktop.py` and run `uv run --python 3.12 --no-sync python try_desktop.py`:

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

SDK calls return synchronously. Use `app.read(view="both")` when you need an image; MCP delivers text, images, and action receipts to the agent. Games and custom-drawn canvases can use screenshots and coordinate input. See [screenshot coordinates and global input](docs/mcp.en.md#4-interface-reference).

## Get started

Run Computer Use on the computer you want to control, with a logged-in, unlocked graphical desktop. First follow the [source build guide](docs/build-from-source.en.md) to prepare your platform's toolchain and system dependencies, then install the SDK and MCP server:

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra mcp
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

Configure your client using the [MCP guide](docs/mcp.en.md#3-connect-your-agent), then ask your agent to make its first observation:

```text
Use computer_use to list the running apps, then inspect the app window I specify.
```

For DeepAgent, change the installation option to `--extra agent` and follow the [DeepAgent guide](docs/deepagent.en.md) to configure a model with tool calling and image input. It also includes a CLI for direct conversations.

<details>
<summary><strong>Platform support and runtime requirements</strong></summary>

| Platform | Requirements |
| --- | --- |
| macOS | macOS 14.0+, Apple silicon or Intel. Accessibility permission is required to read and control apps; Screen Recording permission is required for screenshots. |
| Windows | Windows 10 version 1903 / Build 18362+ or Windows 11, x64. Requires .NET Framework 4.8 or 4.8.1. |
| Linux | glibc, x86_64 or ARM64. Requires PyGObject, AT-SPI 2, the graphical session's D-Bus, and X11 / xkbcommon. Screenshots and simulated mouse and keyboard input require X11. On Wayland, Computer Use can read accessibility trees and perform the accessibility actions exposed by apps. |

The SDK and MCP support standard CPython 3.11–3.15; DeepAgent supports 3.11–3.13. The Linux driver also needs a system Python 3.11+ that can load PyGObject. Debian 13's AT-SPI has been verified; Debian 12's version can time out during app enumeration. Prebuilt wheels must match the operating system, architecture, and applicable glibc requirements. See the [platform build guides](docs/build-from-source.en.md).

</details>

## What happens behind an operation?

| What you ask the SDK to do | What it provides |
| --- | --- |
| Read the current interface | Accessibility trees, window screenshots, and targets identified by name or reference. MCP returns text diffs by default to reduce repeated context. |
| Send input to the target | App, window, and element scopes. On macOS, App / Element operations prefer background or directed input; explicit Computer input methods use the global route. |
| Observe while dragging | Hold with `begin_drag()`, get a new image with `move_and_observe()`, adjust, then `release()`. See [dragging with visual feedback](docs/mcp.en.md#dragging-with-visual-feedback). |
| Check the result | Action receipts and post-action observations remain available, distinguishing dispatch from confirmation. Logs are written to `~/.computer-use/logs`. |
| Reuse application methods | Call `computer.document("compile")` in an SDK session to learn how to discover, write, verify, and publish reusable application methods. |

The basic loop is **observe → act → observe again**. Controls and platform capabilities vary; subsequent observations establish what actually happened.

## Find your way around the code

```mermaid
flowchart LR
    Agent["Your agent"] --> MCP["MCP"]
    DeepAgent["openJiuwen DeepAgent"] --> MCP
    MCP --> SDK["Computer → App → Element"]
    Python["Python application"] --> SDK
    SDK --> Native["macOS · Windows · Linux"]
    Native --> Desktop["Desktop apps"]
```

| Directory | Responsibility |
| --- | --- |
| [`computer_use_engine/`](computer_use_engine) | Public SDK, observations, target resolution, and operation execution |
| [`os_adapter/`](os_adapter) | Native platform drivers and resources |
| [`interface_adapter/mcp/`](interface_adapter/mcp) | MCP tools, persistent Python sessions, and result delivery |
| [`computer_use_agent/`](computer_use_agent) | DeepAgent assembly, model configuration, and CLI |
| [`tests/`](tests) · [`scripts/`](scripts) | Verification, builds, and platform setup |

## Keep exploring

[Build and install](docs/build-from-source.en.md) · [MCP](docs/mcp.en.md) · [DeepAgent](docs/deepagent.en.md) · [SDK API](computer_use_engine/__init__.pyi) · [Release packaging](PACKAGING.md)

Have a desktop task in mind? Open an issue or PR. Include unit tests or a reproducible probe for new behavior, and local build instructions for native driver changes. Keep the engine independent of agent frameworks. See [AGENTS.md](AGENTS.md) for project guidelines.

## License

This project is licensed under [Apache License 2.0](LICENSE).

This product serves solely as a workflow orchestration tool and does not embed any AI model capabilities. When users integrate AI models for specific business scenarios, they shall bear full responsibility for compliance obligations under the EU AI Act and other relevant regulatory frameworks.
