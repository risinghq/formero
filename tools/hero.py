"""Build, render and finish the shots of the Kestrel's run through the canyon.

Run it with Blender from the repository root, after
`python tools/shot/assets.py` and the simulations of `tools/effects.py`:

    blender -b --factory-startup --python tools/hero.py -- 60
    blender -b --factory-startup --python tools/hero.py -- 60 --shot bank --steps

Each shot sees the same flight and the same shells through its own lens, so
the shots cut together. `--draft` renders grey shapes without smoke in seconds a
frame, to judge movement and framing first. `--steps` also writes one still per
compositing layer. `--finish` renders nothing and composites the EXR files of an
earlier run again.
"""

import argparse
import sys
from pathlib import Path
from random import Random

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shot import blast, camerawork, comp, craft, flight, passes, spray, wake, world
from shot.flight import EYE, FPS, FRAMES

OUT = Path("dist/hero").resolve()
UNDRAFTED = ("Air", "Flag", "Flame", "Core", "Diamonds", "Haze", "Jet light")
LOOK = comp.Look(
    subject="Kestrel",
    fog=0.07,
    printed=-0.6,
    exposure={"fire": 0.6, "flash": -3, "burner": -1.5, "sky": 0.6},
    tint={"sky": (1, 0.99, 0.95, 1)},
    flame=(
        (-5, (1.4, 0.09, 0.003, 1)),
        (-1.5, (1.4, 0.34, 0.013, 1)),
        (0.7, (2, 0.85, 0.05, 1)),
        (2.2, (7, 5.2, 1.3, 1)),
    ),
    fog_color=(0.72, 0.7, 0.68, 1),
)


def aircraft(scene):
    """Build the Kestrel, with its flames and lamps in their own light.

    What the flames throw on the scene is a second light, so the finish can
    balance the two. The hot air shines in a third, which is only a mask.
    """
    root, controls = craft.kestrel(jets=True)
    for item in root.children_recursive:
        if item.type not in ("MESH", "LIGHT"):
            continue

        light = "engine"
        if item.name.startswith("Haze"):
            light = "haze"
        elif item.name.startswith("Jet light"):
            light = "burner"
        passes.use_light(scene, item, light)
    return root, controls


def strike(frame, x, y, size, turn, fuel):
    """Aim one shell at the ground below (x, y)."""
    place = Vector((x, y, world.height(x, y)))
    return blast.Strike(frame, place, size, turn, fuel)


def effects(scene, strikes):
    """Play the shells and the dust that the aircraft drags along the wash."""
    random = Random(3)
    rocks = world.load("namaqualand_rocks_01", 0.75)
    for hit in strikes:
        blast.strike(random, scene, hit, rocks)
    wake.show(0).location = wake.CENTER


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
    passes.use_gpu(scene)
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.cycles.max_bounces = 6
    # Both jets are nests of clear skins, and a ray may cross all of them.
    scene.cycles.transparent_max_bounces = 32
    scene.cycles.volume_bounces = 1
    # Unbiased sampling leaves noise in thin smoke that the denoiser tears into
    # flakes. Steps twice as fine look the same, and steps twice as coarse draw
    # flames that are not there when the lens is close.
    scene.cycles.volume_biased = True
    scene.cycles.volume_step_rate = 4
    scene.cycles.volume_max_steps = 256
    scene.cycles.sample_clamp_indirect = 8
    scene.view_settings.view_transform = "AgX"
    return scene


def build(scene, shot, smoke=True):
    # The shells walk up the wash behind the aircraft and just miss it.
    strikes = [
        strike(8, -4, 118, 2.0, 1.1, 0.7),
        strike(20, -3, 102, 2.4, 0.0, 0.9),
        strike(34, 10, 72, 2.2, 2.1, 0.45),
        strike(flight.NEAR_MISS, 1.5, 54, 2.0, 4.0, 1.0),
        strike(70, -20, 24, 2.2, 5.2, 0.85),
    ]
    hits = [hit.frame / FPS for hit in strikes]

    path = [flight.route(frame / FPS) for frame in range(0, FRAMES, 2)]
    # A shell leaves no rock standing where it lands.
    open_ground = path + [hit.place for hit in strikes]
    world.desert(scene, EYE, open_ground, shot.flagged)
    root, controls = aircraft(scene)
    flight.fly(root, controls, hits)
    camerawork.operate(scene, root, strikes, shot)
    if smoke:
        effects(scene, strikes)
        blast.spare(root)
    passes.enable_passes(scene, 4, 420)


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
    layers = comp.build(scene, folder / f"{frame:03}.exr", LOOK)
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
        build(scene, camerawork.SHOTS[options.shot], smoke=not options.draft)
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
