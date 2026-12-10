"""Console output of the runners and the agent.

``console.info`` writes a line to standard output and ``console.warning`` or
``console.error`` to standard error, each without a prefix. The handlers look up
``sys.stdout`` and ``sys.stderr`` when they write, so redirected or captured
streams receive the text.
"""
import logging
import sys


class _CurrentStreamHandler(logging.StreamHandler):
    """A StreamHandler bound to whatever sys.stdout or sys.stderr is at write time."""

    def __init__(self, use_stderr: bool):
        self._use_stderr = use_stderr
        super().__init__()

    @property
    def stream(self):
        return sys.stderr if self._use_stderr else sys.stdout

    @stream.setter
    def stream(self, _value):
        """The stream is chosen at write time; StreamHandler's own assignment is ignored."""


def _below_warning(record: logging.LogRecord) -> bool:
    return record.levelno < logging.WARNING


def _make_console() -> logging.Logger:
    logger = logging.getLogger("jiuwen.console")
    if not logger.handlers:
        out = _CurrentStreamHandler(use_stderr=False)
        out.addFilter(_below_warning)
        err = _CurrentStreamHandler(use_stderr=True)
        err.setLevel(logging.WARNING)
        for handler in (out, err):
            handler.setFormatter(logging.Formatter("%(message)s"))
            logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


console = _make_console()
