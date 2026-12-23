import re
import unittest
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
DEMO = Path("docs/demos/computer-use.html")


class ReadmeInteractionTests(unittest.TestCase):
    def test_readers_can_reveal_observations_and_branches_in_both_languages(self):
        for name in ("README.md", "README_CN.md"):
            with self.subTest(readme=name):
                markdown = (ROOT / name).read_text(encoding="utf-8")
                choices = re.findall(
                    r"<details\b[^>]*>\s*<summary>.+?</summary>(.*?)</details>",
                    markdown,
                    re.DOTALL,
                )
                notes = [choice for choice in choices if re.search(r"^\d+ text area\b", choice, re.MULTILINE)]
                runs = [choice for choice in choices if re.search(r"\d+\s*(?:次写入|writes?\b)", choice)]
                self.assertGreaterEqual(len(notes), 2, "Readers can choose between two notes")
                self.assertGreaterEqual(len(runs), 2, "Readers can compare different program inputs")
                self.assertIn(f"]({DEMO.as_posix()})", markdown)

    def test_standalone_demo_matches_the_offline_download(self):
        with ZipFile(ROOT / DEMO.with_suffix(".zip")) as archive:
            self.assertTrue(archive.read(DEMO.name) == (ROOT / DEMO).read_bytes(), "The two demo downloads differ")
