"""Name a result after everything that made it: code, scans, bakes, Blender and settings.

Two results with the same name came from the same inputs, and a changed input
changes the name. So a finished frame never goes stale and never mixes with
frames of another version.
"""

import ast
import hashlib
import json
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
LOCK = TOOLS / "shot" / "assets.lock.json"
EFFECTS = ROOT / "dist" / "effects"


def digest(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def name(parts):
    """A short name for a nested description of inputs."""
    text = json.dumps(parts, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def imported(path):
    """Our own modules that a file imports by name."""
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module]
            modules += [f"{node.module}.{alias.name}" for alias in node.names]
        else:
            continue

        for module in modules:
            source = TOOLS / (module.replace(".", "/") + ".py")
            if source.is_file():
                yield source


def code(*entries):
    """The digest of each file the entries run, by its path in the repository."""
    found = {}
    waiting = [Path(entry).resolve() for entry in entries]
    while waiting:
        path = waiting.pop()
        label = path.relative_to(ROOT).as_posix()
        if label not in found:
            found[label] = digest(path)
            waiting.extend(imported(path))
    return found


def bake(effect, blender):
    """The name a simulation should have, from the code that makes it."""
    runner = TOOLS / "effects.py"
    sources = code(TOOLS / "shot" / f"{effect}.py")
    sources[runner.relative_to(ROOT).as_posix()] = digest(runner)
    return name({"code": sources, "blender": blender})


def stamp(effect):
    """What was written down about the simulation now on disk, if anything."""
    path = EFFECTS / f"{effect}.json"
    return json.loads(path.read_text()) if path.exists() else None


def contents(folder):
    """The digest of each file below a folder."""
    return {
        path.relative_to(folder).as_posix(): digest(path)
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def finish(plan):
    """The name of a grade: what turns light layers into pictures."""
    return name({"code": code(TOOLS / "finish.py"), "blender": plan["blender"]})


def take(plan, part):
    """The name of a part's layers. The frame number is in the file name instead."""
    settings = plan["parts"][part]
    return name(
        {
            "code": code(TOOLS / "take.py"),
            "scans": digest(LOCK),
            # A simulation counts by what it contains: two bakes of the same
            # code are not promised to be equal.
            "bakes": {effect: name(stamp(effect)["files"]) for effect in plan["bakes"]},
            "blender": plan["blender"],
            "look": [settings["shot"], settings["percent"], settings["samples"]],
        }
    )
