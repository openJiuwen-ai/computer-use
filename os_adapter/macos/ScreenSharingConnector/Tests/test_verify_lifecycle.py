# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run with python -O as well to exercise the standalone acceptance script."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import verify_lifecycle


class LifecycleValidationTests(unittest.TestCase):
    def test_invalid_connection_is_rejected_before_signalling_any_process(self):
        reply = SimpleNamespace(returncode=0, stdout=json.dumps({"state": "disconnected", "pid": 42}))
        with (
            patch.object(verify_lifecycle.subprocess, "run", return_value=reply),
            patch.object(verify_lifecycle.os, "kill", side_effect=ProcessLookupError) as signal_process,
            self.assertRaisesRegex(RuntimeError, "concurrent.*connected"),
        ):
            verify_lifecycle.verify("connector", "B")
        signal_process.assert_not_called()
