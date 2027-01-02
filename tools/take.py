"""Render the light layers of a shot's frames inside Blender.

`round.py` runs it, and `finish.py` turns the layers into pictures. The record
is written last, so layers with a record are finished.
"""

import argparse
import json
import platform
import sys
import time
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shot import camerawork, crosswind, passes, spray
from shot.stage import stage


def device(scene):
    if scene.cycles.device == "CPU":
        return "CPU"
    return bpy.context.preferences.addons["cycles"].preferences.compute_device_type


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("frames", type=int, nargs="+")
    parser.add_argument("--shot", required=True)
    parser.add_argument("--percent", type=int, required=True)
    parser.add_argument("--samples", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])

    out = options.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    scene = stage()
    scene.render.resolution_percentage = options.percent
    crosswind.build(scene, camerawork.SHOTS[options.shot])

    for frame in options.frames:
        began = time.time()
        spray.bake(scene, frame)
        passes.write_passes(scene, frame, out / f"{frame:03}.exr", options.samples)

        record = {
            "frame": frame,
            "device": device(scene),
            "machine": platform.node(),
            "seconds": round(time.time() - began),
        }
        (out / f"{frame:03}.json").write_text(json.dumps(record, indent=1))
        print("TOOK", json.dumps(record), flush=True)


if __name__ == "__main__":
    main()
