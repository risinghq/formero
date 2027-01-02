"""The promises a round depends on: names follow inputs, and bad frames are caught."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import recipe
import round as rounds

PLAN = {
    "name": "trial",
    "entry": "tools/film.py",
    "blender": "5.3.0 abc",
    "bakes": ["fire"],
    "parts": {
        "video": {"shot": "pass", "frames": [0, 2], "percent": 20, "samples": 12},
        "still": {"shot": "pass", "frames": [0], "percent": 100, "samples": 32},
    },
}


class Repository(unittest.TestCase):
    """A small repository on disk, in the shape the tools expect."""

    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.root = Path(place.name).resolve()
        self.write("tools/film.py", "from shot import fire\n")
        self.write("tools/take.py", "import film\n")
        self.write("tools/effects.py", "from shot import fire\n")
        self.write("tools/shot/fire.py", "from shot.air import WIND\n")
        self.write("tools/shot/air.py", "WIND = 1\n")
        self.write("tools/shot/street.py", "STALLS = 3\n")
        self.write("tools/shot/assets.lock.json", "{}")
        self.stamp({"fire.vdb": "one"})

        tools = self.root / "tools"
        for target, name, value in (
            (recipe, "ROOT", self.root),
            (recipe, "TOOLS", tools),
            (recipe, "LOCK", tools / "shot" / "assets.lock.json"),
            (recipe, "EFFECTS", self.root / "dist" / "effects"),
            (rounds, "FRAMES", self.root / "dist" / "frames"),
            (rounds, "KEPT", self.root / "dist" / "effects-kept"),
        ):
            change = patch.object(target, name, value)
            change.start()
            self.addCleanup(change.stop)

    def write(self, label, text):
        path = self.root / label
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def stamp(self, files, name="old"):
        text = json.dumps({"recipe": name, "files": files})
        self.write("dist/effects/fire.json", text)

    def frame(self, number, **changes):
        where = rounds.folder(PLAN, "video")
        where.mkdir(parents=True, exist_ok=True)
        record = {
            "frame": number,
            "device": "OPTIX",
            "size": [384, 216],
            "spread": 0.2,
            "pixels": str(number),
        }
        (where / f"{number:03}.png").write_bytes(b"picture")
        (where / f"{number:03}.json").write_text(json.dumps(record | changes))


class Names(Repository):
    def test_a_module_imported_by_a_module_changes_the_name(self):
        before = recipe.take(PLAN, "video")
        self.write("tools/shot/air.py", "WIND = 2\n")
        self.assertNotEqual(recipe.take(PLAN, "video"), before)

    def test_code_the_shot_never_loads_leaves_its_frames_valid(self):
        before = recipe.take(PLAN, "video")
        self.write("tools/shot/street.py", "STALLS = 4\n")
        self.assertEqual(recipe.take(PLAN, "video"), before)

    def test_another_simulation_changes_the_name(self):
        before = recipe.take(PLAN, "video")
        self.stamp({"fire.vdb": "two"})
        self.assertNotEqual(recipe.take(PLAN, "video"), before)

    def test_a_simulation_returns_when_its_code_does(self):
        self.stamp({"fire.vdb": "one"}, recipe.bake("fire", PLAN["blender"]))
        self.write("dist/effects/fire/fire.vdb", "one")
        first = recipe.bake("fire", PLAN["blender"])

        self.write("tools/shot/air.py", "WIND = 2\n")
        self.assertFalse(rounds.current(PLAN, "fire"))
        rounds.keep("fire")

        self.write("tools/shot/air.py", "WIND = 1\n")
        self.assertTrue(rounds.restore("fire", first))
        self.assertTrue(rounds.current(PLAN, "fire"))


class Faults(Repository):
    def test_sound_frames_pass(self):
        self.frame(0)
        self.frame(2)
        self.assertEqual(list(rounds.faults(PLAN, "video")), [])

    def test_a_picture_without_its_record_is_missing(self):
        self.frame(0)
        self.frame(2)
        (rounds.folder(PLAN, "video") / "002.json").unlink()
        self.assertEqual(list(rounds.faults(PLAN, "video")), ["002 is missing"])

    def test_mixed_flat_and_repeated_frames_are_caught(self):
        self.frame(0, pixels="same")
        self.frame(2, pixels="same", spread=0.0, device="CPU")
        self.assertEqual(len(list(rounds.faults(PLAN, "video"))), 3)


if __name__ == "__main__":
    unittest.main()
