import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from models import CatListing
from scheduler import kitten_record, load_state, save_state


class StateTests(unittest.TestCase):
    def test_loads_old_state_without_matching_kittens(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "seen.json"
            path.write_text('{"seen_ids": ["nami-2"]}', encoding="utf-8")
            seen, inspected, kittens = load_state(path)
            self.assertEqual(seen, {"nami-2"})
            self.assertEqual(inspected, set())
            self.assertEqual(kittens, [])

    def test_saves_matching_kitten_profile_url(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "seen.json"
            cat = CatListing(
                name="ENID",
                url="https://spcaroussillon.com/en/cat/enid-2/",
                age_text="2 months old",
                age_months=2,
            )
            save_state(path, {cat.id}, {cat.id}, [kitten_record(cat)])
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["inspected_ids"], ["enid-2"])
            self.assertEqual(
                data["matching_kittens"][0]["url"],
                "https://spcaroussillon.com/en/cat/enid-2/",
            )


if __name__ == "__main__":
    unittest.main()
