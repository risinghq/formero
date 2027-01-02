"""Make a round of a film the same way every time, and only what is missing of it.

    python tools/round.py plan rounds/crosswind.toml
    python tools/round.py bake rounds/crosswind.toml
    python tools/round.py render rounds/crosswind.toml pass-video
    python tools/round.py check rounds/crosswind.toml
    python tools/round.py cut rounds/crosswind.toml

Frames land in `dist/frames/PART-NAME/`, where NAME comes from `recipe.py`. Set
BLENDER to the program to use. `render` takes `--frames` and `--expect NAME`, so
a second machine can share the work and refuses it when its inputs differ.
`--seats` runs several Blenders at once: most of a small frame is work for one
processor core, so they share a graphics card well.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from itertools import batched, pairwise
from pathlib import Path
from statistics import median

import recipe

FRAMES = recipe.ROOT / "dist" / "frames"
KEPT = recipe.ROOT / "dist" / "effects-kept"
ROUNDS = recipe.ROOT / "dist" / "rounds"
SIZE = (1920, 1080)
FPS = 24
# Blender now and then dies for lack of memory. A short batch loses little.
BATCH = 8
ATTEMPTS = 2


def read(path):
    plan = tomllib.loads(path.read_text())
    plan["name"] = path.stem
    for settings in plan["parts"].values():
        if "frames" not in settings:
            last = settings["last"] + 1
            settings["frames"] = list(range(settings["first"], last, settings["step"]))
    return plan


def folder(plan, part):
    return FRAMES / f"{part}-{recipe.take(plan, part)}"


def record(where, frame):
    path = where / f"{frame:03}.json"
    return json.loads(path.read_text()) if path.exists() else None


def missing(plan, part, where):
    return [
        frame
        for frame in plan["parts"][part]["frames"]
        if not (record(where, frame) and (where / f"{frame:03}.png").exists())
    ]


def blender(plan):
    """The path of Blender, once it proves to be the build the round names."""
    program = os.environ.get("BLENDER", "blender")
    text = subprocess.run(
        [program, "--version"], capture_output=True, text=True, check=True
    ).stdout
    version = re.search(r"Blender (\S+)", text)[1]
    build = re.search(r"(?:build hash:|\(hash) (\w+)", text)[1]
    if f"{version} {build}" != plan["blender"]:
        sys.exit(f"this is Blender {version} {build}, not {plan['blender']}")
    return program


def run(program, script, *words):
    command = [program, "-b", "--factory-startup", "--python-exit-code", "1"]
    command += ["--python", f"tools/{script}", "--", *map(str, words)]
    return subprocess.run(
        command, cwd=recipe.ROOT, stdin=subprocess.DEVNULL, check=False
    ).returncode


def current(plan, effect):
    """Whether the simulation on disk came from the present code."""
    stamp = recipe.stamp(effect)
    return bool(stamp) and stamp["recipe"] == recipe.bake(effect, plan["blender"])


def keep(effect):
    """Set the present simulation aside under its name, for a later return."""
    stamp = recipe.stamp(effect)
    if not stamp:
        return
    KEPT.mkdir(parents=True, exist_ok=True)
    aside = KEPT / f"{effect}-{stamp['recipe']}"
    (recipe.EFFECTS / effect).rename(aside)
    (recipe.EFFECTS / f"{effect}.json").rename(aside.with_suffix(".json"))


def restore(effect, wanted):
    aside = KEPT / f"{effect}-{wanted}"
    if not aside.exists():
        return False
    aside.rename(recipe.EFFECTS / effect)
    aside.with_suffix(".json").rename(recipe.EFFECTS / f"{effect}.json")
    return True


def bake(plan, options):
    for effect in plan["bakes"]:
        if current(plan, effect):
            print(effect, "is up to date")
            continue

        wanted = recipe.bake(effect, plan["blender"])
        place = recipe.EFFECTS / effect
        if place.exists() and not recipe.stamp(effect):
            sys.exit(f"{place} has no record of its origin: move it away first")
        keep(effect)
        if restore(effect, wanted):
            print(effect, "returned from", KEPT)
            continue

        began = time.time()
        if run(blender(plan), "effects.py", effect):
            sys.exit(f"{effect} did not bake")
        stamp = {
            "recipe": wanted,
            "seconds": round(time.time() - began),
            "files": recipe.contents(place),
        }
        (recipe.EFFECTS / f"{effect}.json").write_text(json.dumps(stamp, indent=1))
        print(effect, "baked in", stamp["seconds"], "s")


def inputs(plan):
    """Every input that is absent or is not the file it should be."""
    lock = json.loads(recipe.LOCK.read_text())
    store = recipe.ROOT / "dist" / "assets"
    for label, expected in lock.items():
        path = store / label
        if not path.exists() or recipe.digest(path) != expected:
            yield f"scan {label}"

    for effect in plan["bakes"]:
        if not current(plan, effect):
            yield f"simulation {effect} (run bake)"
        elif recipe.contents(recipe.EFFECTS / effect) != recipe.stamp(effect)["files"]:
            yield f"simulation {effect}, whose files changed after the bake"


def render(plan, options):
    bad = list(inputs(plan))
    if bad:
        sys.exit("wrong inputs:\n  " + "\n  ".join(bad))

    program = blender(plan)
    settings = plan["parts"][options.part]
    where = folder(plan, options.part)
    if options.expect and not where.name.endswith(options.expect):
        sys.exit(f"this machine would make {where.name}, not {options.expect}")

    look = []
    for key in ("shot", "percent", "samples"):
        look += [f"--{key}", settings[key]]
    for _ in range(ATTEMPTS):
        asked = options.frames or settings["frames"]
        left = [frame for frame in missing(plan, options.part, where) if frame in asked]
        share = min(BATCH, -(-len(left) // options.seats) or 1)

        def film(batch):
            # Blender loads the code when it starts, so a change would show here.
            if folder(plan, options.part) == where:
                run(program, "take.py", *batch, *look, "--out", where)

        with ThreadPoolExecutor(options.seats) as seats:
            list(seats.map(film, batched(left, share)))
        if folder(plan, options.part) != where:
            sys.exit("the code changed during the render: start it again")

    left = [frame for frame in missing(plan, options.part, where) if frame in asked]
    if left:
        sys.exit(f"{where.name} still lacks {left}")
    print(where.name, "is complete for the frames asked")


def faults(plan, part):
    """What a machine can tell is wrong with a part's frames."""
    where = folder(plan, part)
    settings = plan["parts"][part]
    for frame in missing(plan, part, where):
        yield f"{frame:03} is missing"

    found = [record(where, frame) for frame in settings["frames"]]
    found = [item for item in found if item]
    devices = {item["device"] for item in found}
    if len(devices) > 1:
        yield f"frames come from different kinds of device: {sorted(devices)}"

    size = [side * settings["percent"] // 100 for side in SIZE]
    for item in found:
        if item["size"] != size:
            yield f"{item['frame']:03} is {item['size']}, not {size}"
        if item["spread"] < 0.02:
            yield f"{item['frame']:03} is almost one flat colour"
    for before, after in pairwise(found):
        if before["pixels"] == after["pixels"]:
            yield f"{before['frame']:03} and {after['frame']:03} are the same picture"


def check(plan, options):
    failed = False
    for part in plan["parts"]:
        for fault in faults(plan, part):
            failed = True
            print(f"{part}: {fault}")
    if failed:
        sys.exit(1)
    print("every frame is present and sound")


def show(plan, options):
    for effect in plan["bakes"]:
        print(f"{effect}: {'baked' if current(plan, effect) else 'needs a bake'}")
        if not recipe.stamp(effect):
            sys.exit("no part has a name until its simulations exist")

    for part, settings in plan["parts"].items():
        where = folder(plan, part)
        left = missing(plan, part, where)
        times = [
            item["seconds"] for f in settings["frames"] if (item := record(where, f))
        ]
        pace = f", {median(times):.0f} s a frame" if times else ""
        print(f"{where.name}: {len(left)} of {len(settings['frames'])} missing{pace}")
        if left:
            print("  frames", *left)


def encode(where, frames, step, out):
    """Join a part's frames into a video that plays at the film's speed."""
    listing = out.with_suffix(".txt")
    lines = [
        f"file '{where / f'{frame:03}.png'}'\nduration {step / FPS}" for frame in frames
    ]
    listing.write_text("\n".join(lines) + "\n")
    command = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0"]
    command += ["-i", listing, "-vf", "scale=1152:648:flags=lanczos"]
    command += ["-r", str(FPS // step), "-c:v", "libx264", "-crf", "16"]
    command += ["-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    subprocess.run(command, check=True)
    listing.unlink()


def commit(files):
    """The commit the code is in. A round of unsaved code cannot be made again."""
    git = ["git", "-C", recipe.ROOT]
    diff = [*git, "diff", "--quiet", "HEAD", "--", *files]
    if subprocess.run(diff, check=False).returncode:
        sys.exit("commit the code first: this round could not be made again")
    return subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()


def cut(plan, options):
    """Collect a finished round in one folder, with a record of its origin."""
    check(plan, options)
    sources = recipe.code(recipe.ROOT / plan["entry"], recipe.TOOLS / "take.py")
    origin = commit([*sources, recipe.LOCK, options.plan.resolve()])

    takes = {part: folder(plan, part) for part in plan["parts"]}
    out = (
        ROUNDS / f"{plan['name']}-{recipe.name([path.name for path in takes.values()])}"
    )
    out.mkdir(parents=True, exist_ok=True)
    for part, where in takes.items():
        settings = plan["parts"][part]
        if "step" in settings:
            encode(where, settings["frames"], settings["step"], out / f"{part}.mp4")
            continue
        for frame in settings["frames"]:
            picture = where / f"{frame:03}.png"
            (out / f"{settings['shot']}-{frame:03}.png").write_bytes(
                picture.read_bytes()
            )

    origins = {
        "commit": origin,
        "blender": plan["blender"],
        "takes": {part: where.name for part, where in takes.items()},
        "files": recipe.contents(out),
    }
    (out / "origin.json").write_text(json.dumps(origins, indent=1) + "\n")
    print(out)


STEPS = {"plan": show, "bake": bake, "render": render, "check": check, "cut": cut}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=STEPS)
    parser.add_argument("plan", type=Path)
    parser.add_argument("part", nargs="?")
    parser.add_argument("--frames", type=int, nargs="+")
    parser.add_argument("--expect")
    parser.add_argument("--seats", type=int, default=1)
    options = parser.parse_args()

    plan = read(options.plan)
    if options.step == "render" and options.part not in plan["parts"]:
        parser.error(f"name one part: {', '.join(plan['parts'])}")
    STEPS[options.step](plan, options)


if __name__ == "__main__":
    main()
