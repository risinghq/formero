"""Render one subject in any style, from the choices in `shot/style.py`.

Run it with Blender from the repository root:

    blender -b --factory-startup --python tools/styles.py -- street --style cel
    blender -b --factory-startup --python tools/styles.py -- kestrel --percent 25

Without `--style` it renders them all. Each style leaves a multilayer EXR and a
finished PNG for each frame in `dist/styles/`. `--finish` applies the compositor
layers again to frames you already rendered.
"""

import argparse
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shot import comp, craft, passes, street, table
from shot.style import STYLES

OUT = Path("dist/styles").resolve()
FPS = 24


def kestrel():
    root, _ = craft.kestrel()
    return root


SUBJECTS = {"street": street.build, "kestrel": kestrel}


def stage(style):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.render.engine = "CYCLES"
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.render.use_motion_blur = style.shutter > 0
    scene.render.motion_blur_shutter = style.shutter or 0.5
    scene.cycles.max_bounces = 6
    scene.cycles.sample_clamp_indirect = 8
    scene.view_settings.view_transform = style.view
    return scene


def meshes_below(root):
    return [item for item in root.children_recursive if item.type == "MESH"]


def dress_up(scene, root, floor, style):
    """Give the subject the style's shape, and every material its surface."""
    for item in meshes_below(root):
        style.shape(item)

    items = [*meshes_below(root), floor]
    materials = {slot for item in items for slot in item.data.materials if slot}
    for material in materials:
        style.surface(material)

    for item in items:
        # A glowing part needs a light group, or the finish would lose its light.
        if any(slot and slot.get("glow") for slot in item.data.materials):
            passes.use_light(scene, item, "engine")


def build(scene, subject, style):
    root = SUBJECTS[subject]()
    bpy.context.view_layer.update()
    table.frame_up(scene, root, style.lens)
    if style.floor:
        floor = table.sweep(scene, root, style.floor)
    else:
        floor = table.street_floor(scene, root)

    dress_up(scene, root, floor, style)
    table.key_light(scene, style)
    table.sky(scene, style)
    passes.enable_passes(scene, 1, 100)
    passes.enable_drawing(scene)


def render(subject, name, options):
    style = STYLES[name]
    folder = OUT / subject / name
    folder.mkdir(parents=True, exist_ok=True)
    scene = stage(style)
    scene.render.resolution_percentage = options.percent
    if not options.finish:
        build(scene, subject, style)

    for frame in options.frames:
        layers = folder / f"{frame:03}.exr"
        if not options.finish:
            pose = frame - frame % style.hold
            passes.write_passes(scene, pose, layers, options.samples)
        scene.frame_set(frame)
        comp.build(scene, layers, style.look)
        comp.write_frame(scene, folder / f"{frame:03}.png")
        print("STYLE", subject, name, frame)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("subject", choices=SUBJECTS)
    parser.add_argument("--style", choices=STYLES, nargs="+", default=list(STYLES))
    parser.add_argument("--frames", type=int, nargs="+", default=[10])
    parser.add_argument("--percent", type=int, default=50)
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--finish", action="store_true")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])

    for name in options.style:
        render(options.subject, name, options)


if __name__ == "__main__":
    main()
