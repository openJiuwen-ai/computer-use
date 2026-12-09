"""Exercise the documented CLI from the repository root using an archived case."""

import os
import subprocess
import unittest
from pathlib import Path


class HistoryLookupTest(unittest.TestCase):
    def test_cua_0415_finds_initial_observation_and_fix(self):
        root = Path(__file__).resolve().parents[2]
        env = {**os.environ, "LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
        env.pop("PYTHONIOENCODING", None)
        result = subprocess.run(
            ["uv", "run", "--script", ".agents/tools/history_index.py", "--find", "CUA-0415"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        paths = {root / line.strip() for line in result.stdout.splitlines() if line.startswith("  ")}
        for record in (
            "issues/2026/12/I_20261208_0125_date-fields-collapse.md",
            "bugfix/2026/12/B_20261209_1031_selection-range-observation.md",
        ):
            with self.subTest(record=record):
                expected = root / ".agents/agent-docs/history" / record
                self.assertIn(expected, paths)
                self.assertTrue(expected.is_file())


if __name__ == "__main__":
    unittest.main()
