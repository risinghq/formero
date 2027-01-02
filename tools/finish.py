"""Grade rendered light layers into pictures and write down how each came out.

`round.py` runs it with Blender, after `take.py` rendered the layers. It builds
no scene, so a change of grade needs no render. The record is written last, so a
picture with a record is finished.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shot import comp, look
from shot.stage import stage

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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("frames", type=int, nargs="+")
    parser.add_argument("--layers", type=Path, required=True)
    parser.add_argument("--percent", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])

    layers, out = options.layers.resolve(), options.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for frame in options.frames:
        # An empty scene for each frame, or the images of the last one pile up.
        scene = stage()
        scene.render.resolution_percentage = options.percent
        for stamp in STAMPS:
            setattr(scene.render, f"use_stamp_{stamp}", False)
        scene.frame_set(frame)

        picture = out / f"{frame:03}.png"
        comp.build(scene, layers / f"{frame:03}.exr", look.CROSSWIND)
        comp.write_frame(scene, picture)
        record = {"frame": frame, **measure(picture)}
        (out / f"{frame:03}.json").write_text(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()
