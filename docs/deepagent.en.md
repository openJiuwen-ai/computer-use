# DeepAgent: build, install and integrate from source

[Back to README](../README.md) | [简体中文](deepagent.md) | [MCP integration](mcp.en.md)

Integrate Computer Use DeepAgent into an application, or add its desktop tools to an existing openJiuwen DeepAgent.

## 1. Prepare the environment

Follow the [source build guide](build-from-source.en.md) to set up Rust, the platform tools, and desktop permissions. DeepAgent uses Python 3.11–3.13; the commands below use 3.12.

## 2. Install from source and build the backend

```bash
git clone https://gitcode.com/openJiuwen/computer-use.git
cd computer-use
uv sync --python 3.12 --no-dev --extra agent
```

The SDK, MCP and Agent code are installed in editable mode into the checkout's `.venv`, together with openJiuwen and other Agent dependencies. This command selects Python 3.12. Use `--python 3.11` or `--python 3.13` to match an existing environment. Run the following commands from the checkout root.

Build or prepare the native backend, then check desktop access:

```bash
uv run --python 3.12 --no-sync computer-use-build
uv run --python 3.12 --no-sync computer-use-permissions
```

## 3. Create a desktop agent

For a wheel installation, select the `agent` extra. It includes MCP and requires `openjiuwen>=0.1.19.post3`.

Configure a model that supports tool calls and image input using openJiuwen's `ModelClientConfig` and `ModelRequestConfig`. The example reads the provider, endpoint, credentials and model name from `MODEL_PROVIDER`, `API_BASE`, `API_KEY` and `MODEL_NAME`.

`ComputerUseAgent` inherits the standard DeepAgent `invoke()` and `stream()` interfaces and works with `Runner`. Pass a native openJiuwen `Model` and retain `conversation_id` for follow-up messages:

```python
import asyncio
import os

from openjiuwen.core.foundation.llm import Model, ModelClientConfig, ModelRequestConfig

from computer_use_agent import create_agent


async def main():
    model = Model(
        model_client_config=ModelClientConfig(
            client_provider=os.getenv("MODEL_PROVIDER", "OpenAI"),
            api_base=os.environ["API_BASE"],
            api_key=os.environ["API_KEY"],
        ),
        model_config=ModelRequestConfig(model=os.environ["MODEL_NAME"]),
    )
    async with create_agent(model) as agent:
        conversation_id = "desktop-conversation"
        print(await agent.invoke({"query": "List the running applications", "conversation_id": conversation_id}))
        async for chunk in agent.stream({"query": "Inspect the calculator window", "conversation_id": conversation_id}):
            print(chunk)


asyncio.run(main())
```

Save the complete example above as `desktop_agent.py` and run it from the source checkout:

```bash
uv run --python 3.12 --no-sync python desktop_agent.py
```

First check application enumeration, then use the streaming call to inspect actual window text and screenshots. Enumeration only verifies local backend calls; desktop access also requires the relevant permissions and successful observations.

`AgentConfig.allow_global_input` defaults to `True`. Set it to `False` to restrict global input in the local MCP session. Set `AgentConfig.mcp` to a `McpConfig` to connect to another MCP host. The async context manager closes the computer-operation session when the conversation ends.

## 4. Integrate an existing openJiuwen project

The host project must also use Python 3.11, 3.12 or 3.13. In its directory, add this checkout as an editable dependency to the host environment:

```bash
uv add --editable /absolute/path/to/computer-use --extra agent
```

Replace the path with the checkout whose native backend you built above. For a pip-managed host environment, run `python -m pip install -e "/absolute/path/to/computer-use[agent]"` instead. Reuse the project's model configuration. The default MCP subprocess uses the host Python environment, so these dependencies must also be installed there.

Existing openJiuwen DeepAgent applications can also add the standard tools provided by `ComputerUseToolkit`:

```python
from openjiuwen.harness import create_deep_agent

from computer_use_agent import ComputerUseToolkit


async def run(model):
    async with ComputerUseToolkit() as desktop:
        agent = create_deep_agent(
            model,
            tools=desktop.tools,
            system_prompt=desktop.system_prompt,
            parallel_tool_calls=False,
            enable_tool_resilience_rail=False,
            enable_sys_operation=False,
            enable_read_image_multimodal=True,
        )
        return await agent.invoke({"query": "List the running applications"})
```

## 5. Run directly with the CLI

The same agent can also run from the CLI. First run `uv run --python 3.12 --no-sync computer-use-agent --init-config` and fill in `model`, `provider`, `api_base` and `api_key` in `~/.computer-use/agent/config.json`. Start a conversation or pass a task to execute once:

```bash
uv run --python 3.12 --no-sync computer-use-agent
uv run --python 3.12 --no-sync computer-use-agent "Open the meeting scheduling form and stop before submitting"
```

Run `uv run --python 3.12 --no-sync computer-use-agent --help` for CLI options.

The model's history retains screenshots by observation scope. An identical screenshot reuses the existing image for
that scope, preserving its pixels and coordinates. Text history folds identical full trees and retains distinct
baselines, diffs, and action receipts.

The Agent discovers applications on demand. Pass `--desktop-check` or set `AgentConfig(check_desktop=True)` for an
additional catalogue diagnostic before the first model request. Failures are reported and the Agent can continue.

Pass `--pause-on-user-input` or set `AgentConfig(pause_on_user_input=True)` to hold desktop dispatch when recent mouse
or keyboard activity is detected. After the desktop becomes idle, the Agent is prompted to observe again. The held
call is left unsent. The wait is bounded to 60 seconds. Activity is checked between desktop calls using the Agent's
local session idle time on [macOS Core Graphics](https://developer.apple.com/documentation/coregraphics/cgeventsourcestateid),
[Windows GetLastInputInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo), and
the [X11 Screen Saver Extension](https://www.x.org/releases/X11R7.7/doc/scrnsaverproto/saver.pdf).

## 6. Compile an application method

Run `uv run --extra agent --extra compile computer-use-agent` with a configured model and local desktop backend.
On macOS, ask “Use Calculator to add 17 and 25 and report the display.” After the task, ask “Compile that operation.”
Then request a different calculation, such as 83 + 19. A write method can remain a draft until a newly requested
operation verifies it. Published methods are discoverable in later conversations. Use `--conversation-id <name>`
to continue a Compile discussion across CLI restarts, or `/compile <task ID>` to select a recorded task.

Compile saves generated application packages and drafts in `~/.computer-use/agent/compile` by default.
To use another location, set `compile_dir` to a directory outside the checkout.
Add that directory to `PYTHONPATH` to import published methods in a Python process with the SDK installed.

```python
from computer_use import Computer
from compiled_apps.calculator import Calculator

with Computer() as computer:
    value = Calculator(computer).calculate(left=83, operator="+", right=19)
```

Each method resolves the current target and verifies the observed result for this invocation. Adding another
method, such as `read_display()`, preserves existing methods. For LibreOffice Calc, ask to change the decimal
format of a numeric range in an open local `.xlsx` file and save it. Supply the absolute path, exact worksheet
name, range and precision. Compilation reads back the workbook and checks changed parameters and a missing sheet
on disposable fixtures. The published `calc.format_number_range` method can also satisfy one part of a longer task.

Run the paired benchmark in a fresh directory under your local benchmark archive.

```bash
uv run --extra agent --extra compile python -m scripts.evaluation.compile_benchmark \
  --pairs 4 --output "$HOME/.computer-use/agent/benchmarks/calc-$(date +%Y%m%d-%H%M%S)"
```

The benchmark measures compilation separately, alternates the baseline and compiled arms, and checks the saved
workbook and the requested answer. The summary reports provider tokens, native commands, latency and break-even
repeats. Disable the feature with `compile_enabled=false`.

To measure a user who has already selected the cells, use `--pairs 2 --preselected --max-iterations 40` and a fresh
`--output` directory. The benchmark verifies the selection in the Calc window before timing each arm. One pair
requests formatting alone. The other also asks the agent to read a batch identifier.

## 7. Update the source

Follow the [source build guide](build-from-source.en.md#local-development) to update Python, Rust, or the driver. If the host project uses a separate environment, update its installation too. Then restart the application or recreate the Agent/Toolkit session.

See the [MCP interface reference](mcp.en.md#4-interface-reference) for engine calls and observations, and the [packaging guide](../PACKAGING.md) for development packages.
