"""Simulate the smoke, fire and dust that the hero shot plays back.

Run it with Blender from the repository root:

    blender -b --factory-startup --python tools/effects.py -- blast
    blender -b --factory-startup --python tools/effects.py -- blast --look 6 14 30

Each simulation leaves VDB files in `dist/effects/`. `--look` also renders
those frames of it alone, in plain sunlight. `--keep` looks at the files of an
earlier run and simulates nothing. `--voxel` sets the cell size in metres
in place of the effect's own.
"""

import argparse
import sys
import time
from math import radians
from pathlib import Path
from random import Random

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shot import blast, wake, world

EFFECTS = {"blast": blast, "wake": wake}


def look(name, frames):
    """Render an effect alone, as large as the shot shows it."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    EFFECTS[name].show(1)
    world.lights(scene)
    bpy.data.objects["Sun"].rotation_euler = (radians(60), 0, radians(60))
    bpy.ops.mesh.primitive_plane_add(size=600)

    data = bpy.data.cameras.new("Eye")
    data.lens = 38
    eye = bpy.data.objects.new("Eye", data)
    eye.location = (0, -34, 1.7)
    aim = Vector((0, 0, 7)) - eye.location
    eye.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(eye)
    scene.camera = eye

    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.cycles.volume_bounces = 2
    scene.render.resolution_x, scene.render.resolution_y = 640, 480
    for frame in frames:
        scene.frame_set(frame)
        scene.render.filepath = str(Path(f"dist/effects/{name}-{frame:03}").resolve())
        bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("effects", nargs="+", choices=EFFECTS)
    parser.add_argument("--voxel", type=float)
    parser.add_argument("--look", type=int, nargs="*", default=[])
    parser.add_argument("--keep", action="store_true")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])

    for name in options.effects:
        if not options.keep:
            began = time.time()
            bpy.ops.wm.read_factory_settings(use_empty=True)
            effect = EFFECTS[name]
            effect.simulate(Random(5), options.voxel or effect.VOXEL)
            print("BAKED", name, round(time.time() - began), "s")
        if options.look:
            look(name, options.look)


if __name__ == "__main__":
    main()
