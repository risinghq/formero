"""Build, render and finish the hero shot: the Kestrel low through a canyon.

Run it with Blender from the repository root, after
`python tools/shot/assets.py`:

    blender -b --factory-startup --python tools/hero.py -- 60
    blender -b --factory-startup --python tools/hero.py -- 60 --steps

`--steps` also writes one still per compositing layer. `--finish` renders
nothing and composites the EXR files of an earlier run again.
"""

import argparse
import sys
from math import radians
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shot import comp, craft, passes, world

FPS = 24
FRAMES = 96
OUT = Path("dist/hero").resolve()
EYE = Vector((3.2, 0, 0.62))
BANK = radians(-24)
LOOK = comp.Look(subject="Kestrel")


def aircraft(scene):
    """Build the Kestrel, with its burners and lamps in their own light."""
    root, _ = craft.kestrel()
    for item in root.children_recursive:
        if item.type == "MESH":
            passes.use_light(scene, item, "engine")
    return root


def route(second):
    """The flight line: down the wash toward the lens, then past its left."""
    ahead = 118 - 33 * second
    sway = 5 * (ahead / 118) ** 2
    return Vector((-3.4 - sway, EYE.y + ahead, 3.9 + 0.03 * ahead))


def fly(root):
    """Key the aircraft along its route, nose first and banked into the turn."""
    root.rotation_mode = "QUATERNION"
    for frame in range(-1, FRAMES + 2):
        here = route(frame / FPS)
        heading = route((frame + 1) / FPS) - here
        level = heading.to_track_quat("-Y", "Z")

        root.location = here
        root.rotation_quaternion = Quaternion(heading, BANK) @ level
        root.keyframe_insert("location", frame=frame)
        root.keyframe_insert("rotation_quaternion", frame=frame)


def camera(scene, root):
    data = bpy.data.cameras.new("Director")
    data.lens = 38
    data.clip_end = 2000
    data.dof.use_dof = True
    data.dof.aperture_fstop = 2.0
    data.dof.focus_object = root
    eye = bpy.data.objects.new("Director", data)
    scene.collection.objects.link(eye)
    scene.camera = eye
    eye.location = EYE + Vector((0, 0, world.height(EYE.x, EYE.y)))
    for frame in range(-1, FRAMES + 2):
        aim = route(frame / FPS + 0.05) - eye.location
        eye.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
        eye.keyframe_insert("rotation_euler", frame=frame)


def stage():
    """An empty scene with the frame size, frame rate and film settings."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 0
    scene.frame_end = FRAMES - 1
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.engine = "CYCLES"
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    scene.cycles.max_bounces = 6
    scene.cycles.volume_bounces = 1
    scene.cycles.sample_clamp_indirect = 8
    scene.view_settings.view_transform = "AgX"
    return scene


def build(scene):
    world.desert(scene, EYE)
    root = aircraft(scene)
    fly(root)
    camera(scene, root)
    passes.enable_passes(scene, 4, 420)


def finish(scene, frame, steps):
    scene.frame_set(frame)
    layers = comp.build(scene, OUT / f"{frame:03}.exr", LOOK)
    comp.write_frame(scene, OUT / f"{frame:03}.png")
    if not steps:
        return

    for layer in layers:
        layer.mute = True
    comp.write_frame(scene, OUT / f"{frame:03}-00-source.png")
    for index, layer in enumerate(layers, 1):
        layer.mute = False
        name = layer.label.replace(" ", "-").lower()
        comp.write_frame(scene, OUT / f"{frame:03}-{index:02}-{name}.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("frames", type=int, nargs="+")
    parser.add_argument("--percent", type=int, default=50)
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--steps", action="store_true")
    parser.add_argument("--finish", action="store_true")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])

    OUT.mkdir(parents=True, exist_ok=True)
    scene = stage()
    scene.render.resolution_percentage = options.percent
    if not options.finish:
        build(scene)
    for frame in options.frames:
        if not options.finish:
            passes.write_passes(scene, frame, OUT / f"{frame:03}.exr", options.samples)
        finish(scene, frame, options.steps)


if __name__ == "__main__":
    main()
