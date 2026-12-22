"""Persist plugin preferences and import an existing installation's choices."""

from jiuwenswarm.common.config import get_config_raw, update_config

PACKAGE_ID = "openjiuwen.computer-use"
_FIELDS = ("enabled", "pause_on_user_input", "snapshot_keep_last_k")


def _legacy(config):
    react = config.get("react") or {}
    subagents = react.get("subagents") or {}
    return subagents.get("cua_agent") or {}


def _stored(config):
    plugins = config.get("plugins") or {}
    return plugins.get(PACKAGE_ID) or {}


def preferences():
    """Read preferences without opening credentials or mutating the configuration."""
    config = get_config_raw()
    settings = {key: value for key, value in _legacy(config).items() if key in _FIELDS}
    settings.update(_stored(config))
    for key in ("enabled", "compile_enabled"):
        if settings.get(key) is None:
            settings[key] = True
    return settings


def require_enabled() -> None:
    """Recheck the switch after waiting for approval or desktop access."""
    try:
        settings = preferences()
    except Exception as exc:
        raise RuntimeError("Cannot verify Computer Use settings. No desktop action was dispatched.") from exc
    if settings.get("enabled") is not True:
        raise RuntimeError("Computer Use is disabled. No new desktop action was dispatched.")


def update_preference(key, value):
    """Save one setting atomically, importing legacy preferences on first write."""
    if key not in ("enabled", "compile_enabled"):
        raise ValueError(f"Unknown Computer Use preference: {key}")

    def update(config):
        plugins = config.get("plugins") or {}
        settings = plugins.get(PACKAGE_ID) or {}
        for name, previous in _legacy(config).items():
            if name in _FIELDS:
                settings.setdefault(name, previous)
        settings[key] = value
        plugins[PACKAGE_ID] = settings
        config["plugins"] = plugins
        return config

    update_config(update)
