"""Try out frames of the Kestrel's run through the canyon.

Run it with Blender from the repository root, after
`python tools/shot/assets.py` and the simulations of `tools/effects.py`:

    blender -b --factory-startup --python tools/hero.py -- 60
    blender -b --factory-startup --python tools/hero.py -- 60 --shot bank --steps

Each shot sees the same flight and the same shells through its own lens, so
the shots cut together. `--draft` renders grey shapes without smoke in seconds a
frame, to judge movement and framing first. `--steps` also writes one still per
compositing layer. `--finish` renders nothing and composites the EXR files of an
earlier run again. `round.py` makes the frames that are kept.
"""

import argparse
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shot import camerawork, comp, crosswind, look, passes, spray
from shot.stage import stage

OUT = Path("dist/hero").resolve()
UNDRAFTED = ("Air", "Flag", "Flame", "Core", "Diamonds", "Haze", "Jet light")


def draft(scene, shot, frames):
    """Grey shapes in sunlight: enough to judge the flight and the lens."""
    folder = OUT / "draft" / shot
    folder.mkdir(parents=True, exist_ok=True)

    grey = bpy.data.materials.new("Draft")
    scene.view_layers[0].material_override = grey
    for item in scene.objects:
        # Air, flames and shading flags turn solid in grey and block the sun.
        if item.name.startswith(UNDRAFTED):
            item.hide_render = True

    scene.render.use_motion_blur = False
    scene.cycles.samples = 6
    scene.cycles.max_bounces = 1
    scene.cycles.use_denoising = True
    scene.render.use_persistent_data = True

    for frame in frames:
        scene.frame_set(frame)
        scene.render.filepath = str(folder / f"{frame:03}.png")
        bpy.ops.render.render(write_still=True)


def finish(scene, folder, frame, steps):
    scene.frame_set(frame)
    layers = comp.build(scene, folder / f"{frame:03}.exr", look.CROSSWIND)
    comp.write_frame(scene, folder / f"{frame:03}.png")
    if not steps:
        return

    for layer in layers:
        layer.mute = True
    comp.write_frame(scene, folder / f"{frame:03}-00-source.png")
    for index, layer in enumerate(layers, 1):
        layer.mute = False
        name = layer.label.replace(" ", "-").lower()
        comp.write_frame(scene, folder / f"{frame:03}-{index:02}-{name}.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("frames", type=int, nargs="+")
    parser.add_argument("--shot", choices=camerawork.SHOTS, default="pass")
    parser.add_argument("--percent", type=int, default=50)
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--steps", action="store_true")
    parser.add_argument("--finish", action="store_true")
    parser.add_argument("--draft", action="store_true")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])

    folder = OUT / options.shot
    folder.mkdir(parents=True, exist_ok=True)
    scene = stage()
    scene.render.resolution_percentage = options.percent
    if not options.finish:
        shot = camerawork.SHOTS[options.shot]
        crosswind.build(scene, shot, smoke=not options.draft)
    if options.draft:
        draft(scene, options.shot, options.frames)
        return

    for frame in options.frames:
        if not options.finish:
            layers = folder / f"{frame:03}.exr"
            spray.bake(scene, frame)
            passes.write_passes(scene, frame, layers, options.samples)
        finish(scene, folder, frame, options.steps)


if __name__ == "__main__":
    main()
