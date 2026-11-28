import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

spec = importlib.util.spec_from_file_location("public_indexes", Path(__file__).resolve().parents[1] / "scripts/build_public_indexes.py")
indexes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(indexes)


class IndexTests(unittest.TestCase):
    def test_public_navigation_and_duplicate_day_rejection(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "field-notes").mkdir()
            (root / "concepts").mkdir()
            body = "---\ndate: 2026-10-16\n---\nA public observation.\n"
            (root / "field-notes/2026-10-16 - Coastal View.md").write_text(body)
            (root / "concepts/Edith Stein.md").write_text("Public thinker")
            (root / "concepts/README.md").write_text("Old index")
            output = indexes.build_indexes(root)
            self.assertIn("## 1 dated entries", output[Path("field-notes/README.md")])
            self.assertIn("Edith%20Stein.md", output[Path("concepts/README.md")])
            self.assertNotIn("[README]", output[Path("concepts/README.md")])
            (root / "field-notes/2026-10-16 - Duplicate.md").write_text(body)
            with self.assertRaisesRegex(ValueError, "Duplicate public sit date"):
                indexes.build_indexes(root)

    def test_wrong_metadata_fails_closed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "field-notes").mkdir()
            (root / "concepts").mkdir()
            (root / "field-notes/2026-10-16 - Wrong.md").write_text("---\ndate: 2026-10-17\n---\n")
            with self.assertRaisesRegex(ValueError, "mismatched"):
                indexes.build_indexes(root)
