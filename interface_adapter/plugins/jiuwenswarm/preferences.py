"""Persist plugin preferences and import an existing installation's choices."""

from jiuwenswarm.common.config import get_config_raw, update_config

PACKAGE_ID = "openjiuwen.computer-use"
_FIELDS = ("enabled", "pause_on_user_input")
DIRECT_APPROVAL = "direct_desktop_require_approval"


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
    # Desktop and delegated grants never carry over to direct Python calls.
    settings["require_approval"] = settings.get(DIRECT_APPROVAL) is not False
    if settings.get("enabled") is None:
        settings["enabled"] = True
    return settings


def require_enabled() -> dict:
    """Recheck the switch after waiting for approval or desktop access."""
    try:
        settings = preferences()
    except Exception as exc:
        raise RuntimeError("Cannot verify Computer Use settings. No desktop action was dispatched.") from exc
    if settings.get("enabled") is not True:
        raise RuntimeError("Computer Use is disabled. No new desktop action was dispatched.")
    return settings


def update_preference(key, value):
    """Save one setting atomically, importing legacy preferences on first write."""
    if key not in _FIELDS and key != DIRECT_APPROVAL:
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
