"""Persist plugin preferences and import an existing installation's choices."""

from jiuwenswarm.common.config import get_config_raw, update_config

PACKAGE_ID = "openjiuwen.computer-use"
_FIELDS = ("enabled", "require_approval", "max_iterations", "snapshot_keep_last_k", "pause_on_user_input")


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
    return {**{key: value for key, value in _legacy(config).items() if key in _FIELDS}, **_stored(config)}


def update_preference(key, value):
    """Save one setting atomically, importing legacy preferences on first write."""
    if key not in _FIELDS:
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
