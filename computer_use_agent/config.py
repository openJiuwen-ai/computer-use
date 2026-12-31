# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Desktop configuration independent of the model's native configuration."""

import sys
from dataclasses import dataclass, field


@dataclass(frozen=True, kw_only=True)
class McpConfig:
    command: str
    args: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict, repr=False)
    cwd: str | None = None


@dataclass(frozen=True, kw_only=True)
class RoutingConfig:
    """Multi-path routing (GUI / CLI / API); see docs/design/multi-path-routing.md."""

    enabled: bool = True
    min_confidence: float = 0.45
    refuse_floor: float = 0.2
    refuse_after_attempts: int = 5
    allow_destructive: bool = False
    time_weight: float = 0.3
    cost_weight: float = 0.2
    exploration: float = 0.3
    time_scale_s: float = 60.0
    cost_scale: float = 1.0
    gui_ops_estimate: int = 8
    paths_file: str | None = None
    metrics_file: str | None = None
    auto_record_gui: bool = True

    def __post_init__(self):
        if self.min_confidence <= 0 or self.min_confidence > 1:
            raise ValueError("min_confidence must be in (0, 1]")
        if self.time_scale_s <= 0 or self.cost_scale < 0:
            raise ValueError("time_scale_s must be positive and cost_scale non-negative")


@dataclass(frozen=True, kw_only=True)
class AgentConfig:
    """Select managed browser and desktop tools, browser only, or a host-authorized combined session."""

    allow_global_input: bool = True
    input_mode: str = "default"
    mcp: McpConfig | None = None
    max_iterations: int = 40
    context_window: int = 1_000_000
    workspace: str | None = None
    routing: RoutingConfig = field(default_factory=RoutingConfig)
    check_desktop: bool = False
    pause_on_user_input: bool = False
    resume_on_page_idle: bool = False
    require_site_start: bool = False
    continuous_observation: bool = False
    browser: bool = False
    browser_auto: bool = True
    browser_local_query: bool = True
    browser_with_desktop: bool = False
    browser_headless: bool = False
    browser_executable: str | None = None
    browser_timeout_ms: int = 15000
    browser_backend: str = "playwright"
    browser_chooser_cancel: bool = False

    def __post_init__(self):
        if self.input_mode not in ("default", "foreground"):
            raise ValueError("input_mode must be 'default' or 'foreground'")
        if self.allow_global_input is not True and self.allow_global_input is not False:
            raise TypeError("allow_global_input must be a boolean")
        if not isinstance(self.browser_auto, bool):
            raise TypeError("browser_auto must be a boolean")
        if not isinstance(self.browser_local_query, bool):
            raise TypeError("browser_local_query must be a boolean")
        if not isinstance(self.check_desktop, bool) or not isinstance(self.pause_on_user_input, bool):
            raise TypeError("check_desktop and pause_on_user_input must be booleans")
        if not isinstance(self.require_site_start, bool):
            raise TypeError("require_site_start must be a boolean")
        if self.require_site_start and not self.browser_with_desktop:
            raise ValueError("Website-first tasks require combined tools")
        if not isinstance(self.resume_on_page_idle, bool):
            raise TypeError("resume_on_page_idle must be a boolean")
        builtin_cdp = self.browser and self.browser_backend == "cdp" and self.mcp is None
        if self.resume_on_page_idle and not builtin_cdp:
            raise ValueError("Page idle recovery requires the built-in CDP browser.")
        if not isinstance(self.continuous_observation, bool):
            raise TypeError("continuous_observation must be a boolean")
        if not isinstance(self.browser, bool) or not isinstance(self.browser_headless, bool):
            raise TypeError("browser and browser_headless must be booleans")
        if not isinstance(self.browser_with_desktop, bool):
            raise TypeError("browser_with_desktop must be a boolean")
        if self.browser_with_desktop and (not self.browser or self.mcp is not None):
            raise ValueError("Combined tools require browser=True and the built-in desktop service.")
        if type(self.browser_timeout_ms) is not int or self.browser_timeout_ms < 1:
            raise ValueError("browser_timeout_ms must be a positive integer")
        if self.browser_backend not in ("playwright", "cdp"):
            raise ValueError("browser_backend must be playwright or cdp")
        if self.browser and self.input_mode != "default":
            raise ValueError("Browser mode does not support foreground desktop input.")
        if not isinstance(self.browser_chooser_cancel, bool):
            raise TypeError("browser_chooser_cancel must be a boolean")
        if self.browser_chooser_cancel and (self.browser_headless or self.browser_backend != "cdp"):
            raise ValueError("Chooser cancellation requires headed CDP")
        if self.browser_chooser_cancel and self.mcp is not None and "--browser-chooser-cancel" not in self.mcp.args:
            raise ValueError("Custom MCP server must enable chooser cancellation")
        custom_browser = self.browser_timeout_ms != 15000 or self.browser_backend != "playwright"
        if not self.browser and any((self.browser_headless, self.browser_executable, custom_browser)):
            raise ValueError("Browser options require browser=True")
        if self.max_iterations < 1 or self.context_window < 1:
            raise ValueError("max_iterations and context_window must be positive")

    @property
    def mixed_browser(self) -> bool:
        """Only the built-in desktop host guarantees both tool families."""
        return self.browser_auto and not self.browser and self.mcp is None

    def mcp_config(self) -> McpConfig:
        if self.mcp is not None:
            return self.mcp
        from computer_use.native.driver_exec import interpreter_flags

        server = (*interpreter_flags(), "-m", "computer_use_mcp")
        if self.browser and not self.browser_with_desktop:
            return McpConfig(
                command=sys.executable,
                args=(
                    *server,
                    "--browser-headless" if self.browser_headless else "--browser",
                    *(("--browser-chooser-cancel",) if self.browser_chooser_cancel else ()),
                    "--browser-timeout-ms",
                    str(self.browser_timeout_ms),
                    *(("--browser-backend", self.browser_backend) if self.browser_backend != "playwright" else ()),
                    *(("--browser-executable", self.browser_executable) if self.browser_executable else ()),
                ),
            )
        return McpConfig(
            command=sys.executable,
            args=(
                *server,
                *(("--with-browser",) if self.mixed_browser else ()),
                "--allow-global-input" if self.allow_global_input else "--no-allow-global-input",
                *(("--input-mode", self.input_mode) if self.input_mode != "default" else ()),
            ),
        )
