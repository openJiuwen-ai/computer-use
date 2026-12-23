# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the result and retained evidence when a diagnostic needs stdout space."""

from unittest import TestCase

from computer_use_mcp.output import OutputBuffer


class TestDiagnosticSpace(TestCase):
    def test_insufficient_stdout_preserves_the_receipt(self):
        output = OutputBuffer()
        output.TEXT_LIMIT = 80
        receipt = "Action [dispatched]: #1 button."
        output.append({"type": "text", "text": receipt}, merge_text=True)
        self.assertIs(output.reclaim_stdout_for_diagnostic("failure"), False)

        output.append({"type": "text", "text": "log"}, merge_text=True, stdout=True)
        self.assertIs(output.reclaim_stdout_for_diagnostic("failure" * 10), False)
        self.assertEqual(output.content, [{"type": "text", "text": receipt + "\nlog"}])

    def test_reclaimed_space_admits_the_diagnostic(self):
        output = OutputBuffer()
        output.TEXT_LIMIT = 80
        output.append({"type": "text", "text": "x" * output.TEXT_LIMIT}, stdout=True)
        self.assertIs(output.reclaim_stdout_for_diagnostic("failure"), True)
        self.assertTrue(output.content[0]["text"].endswith("failure"))
        self.assertEqual(output.remaining_text_bytes, 0)
