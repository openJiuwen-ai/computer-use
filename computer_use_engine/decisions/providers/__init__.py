# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Model clients for the supported Decisions protocols."""

from threading import Lock

_logging_lock = Lock()
_logging_ready = False


def prepare_core_logging():
    """Configure Core's unused default before the first provider registers its connectors."""
    global _logging_ready
    with _logging_lock:
        if _logging_ready:
            return
        from openjiuwen.core.common.logging.log_config import LogConfig, log_config
        from openjiuwen.core.common.logging.manager import LogManager

        settings = log_config.get_snapshot()
        # In Core 0.1.21 the public get_all_loggers() initializes file handlers.
        # Its readiness flag is the only side-effect-free way to preserve active host logging.
        # pylint: disable-next=protected-access
        if not LogManager._initialized and settings == LogConfig().get_snapshot():
            # Loading defaults directly preserves any loggers already registered by the host.
            log_config.load_from_dict(
                {**settings, "output": ["console"], "interface_output": ["console"], "performance_output": ["console"]}
            )
        _logging_ready = True
