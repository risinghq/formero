"""Render frames of a shot inside Blender and write down how each one came out.

`round.py` runs it. The record is written last, so a frame with a record is
finished.
"""

import argparse
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import hero
from shot import camerawork, comp, passes, spray

# Blender writes these into each file, and they differ on every run.
STAMPS = ("date", "time", "render_time", "memory", "hostname", "filename")


def measure(path):
    """Read a finished frame back: its pixels' digest and how bright it is."""
    image = bpy.data.images.load(str(path), check_existing=False)
    image.colorspace_settings.name = "Non-Color"
    pixels = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(pixels)
    size = list(image.size)
    bpy.data.images.remove(image)

    levels = np.round(pixels * 65535).astype(np.uint16)
    color = pixels.reshape(-1, 4)[:, :3]
    return {
        "size": size,
        "pixels": hashlib.sha256(levels.tobytes()).hexdigest(),
        "mean": round(float(color.mean()), 4),
        "spread": round(float(color.std()), 4),
    }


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
    scene = hero.stage()
    scene.render.resolution_percentage = options.percent
    for stamp in STAMPS:
        setattr(scene.render, f"use_stamp_{stamp}", False)
    hero.build(scene, camerawork.SHOTS[options.shot])

    for frame in options.frames:
        began = time.time()
        layers, picture = out / f"{frame:03}.exr", out / f"{frame:03}.png"
        spray.bake(scene, frame)
        passes.write_passes(scene, frame, layers, options.samples)
        comp.build(scene, layers, hero.LOOK)
        comp.write_frame(scene, picture)

        record = {
            "frame": frame,
            "device": device(scene),
            "machine": platform.node(),
            "seconds": round(time.time() - began),
            **measure(picture),
        }
        (out / f"{frame:03}.json").write_text(json.dumps(record, indent=1))
        print("TOOK", json.dumps(record), flush=True)


if __name__ == "__main__":
    main()
