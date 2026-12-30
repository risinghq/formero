"""Build the rigs, play them, and export each as a .blend and a GLB.

Run it with Blender from the repository root, after
`python tools/shot/assets.py`:

    blender -b --factory-startup --python tools/rig.py -- kestrel arm
    blender -b --factory-startup --python tools/rig.py -- arm --stills

Everything lands in `dist/rig/`. `bun run rig` then plays the GLBs in a
browser and compares every part with the places recorded here.
"""

import argparse
import json
import sys
from math import radians
from pathlib import Path
from random import Random

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shot import craft, hand, world

FPS = 24
OUT = Path("dist/rig").resolve()
CONTACT = 0.001

# Frame, then the controls to key there. A control holds until its next key.
KESTREL_KEYS = {
    0: {"gear": 0, "canopy": 0, "flaps": 0, "sweep": 0, "spin": 0, "compress": 0},
    10: {"gear": 0.4},
    20: {"gear": 0.7, "steer": 0, "roll": 0},
    30: {"gear": 1, "canopy": 1, "flaps": 1, "spin": 0.3, "compress": 1, "roll": 0.2},
    40: {"sweep": 1, "steer": 1},
}
KESTREL_KEYS[0] |= {"throttle": 0.3, "yaw": 0, "pitch": 0, "bank": 0}
KESTREL_KEYS[40] |= {"throttle": 1, "yaw": 1, "pitch": 1, "bank": 1}

# Frame, then the stick's pitch, its roll and the trigger, in degrees.
ARM_KEYS = {
    0: (0, 0, 0),
    10: (14, -10, 0),
    20: (-12, 8, 0),
    30: (4, 14, -12),
    40: (0, 0, 0),
}


def kestrel():
    _, controls = craft.kestrel()
    for frame, pose in KESTREL_KEYS.items():
        for control, value in pose.items():
            controls[control] = float(value)
            controls.keyframe_insert(f'["{control}"]', frame=frame)
    return controls.id_data


def arm():
    armature = hand.arm(Random(3))
    # The pilot's own pose: fingers forward (-Y) and thumb up.
    armature.rotation_euler = (0, radians(-90), radians(90))

    stick, trigger = (armature.pose.bones[name] for name in ("Stick", "Trigger"))
    for frame, (pitch, roll, squeeze) in ARM_KEYS.items():
        stick.rotation_euler = (radians(pitch), 0, radians(roll))
        trigger.rotation_euler.x = radians(squeeze)
        stick.keyframe_insert("rotation_euler", frame=frame)
        trigger.keyframe_insert("rotation_euler", frame=frame)
    return armature


# Each still: the frame, the camera, what it looks at, and the lens.
SUBJECTS = {
    "kestrel": (
        kestrel,
        {
            "down": (30, (-7.5, -8.5, 0.2), (0, 0, -0.4), 42),
            "cockpit": (30, (-2.6, -4.6, 2.3), (0, -2.1, 0.75), 50),
        },
    ),
    "arm": (
        arm,
        {
            "thumb": (0, (-0.46, -0.38, 0.22), (0, -0.09, 0.02), 55),
            "back": (10, (0.42, -0.36, 0.18), (0, -0.09, 0.02), 55),
        },
    ),
}


def check_contact(armature):
    """Every limb and rod must still touch the thing it holds."""
    for bone in armature.pose.bones:
        for solver in bone.constraints:
            if solver.type != "IK":
                continue
            target = armature.pose.bones[solver.subtarget]
            gap = (bone.tail - target.head).length
            if gap > CONTACT:
                frame = bpy.context.scene.frame_current
                raise RuntimeError(f"Frame {frame}: {bone.name} misses by {gap:.4f} m")


def bounds():
    """The box around every mesh as it is posed now, in glTF's Y-up axes."""
    graph = bpy.context.evaluated_depsgraph_get()
    boxes = {}
    for item in bpy.context.scene.objects:
        if item.type != "MESH":
            continue
        posed = item.evaluated_get(graph)
        mesh = posed.to_mesh()
        points = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", points)
        posed.to_mesh_clear()

        matrix = np.array(posed.matrix_world)
        x, y, z = (points.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]).T
        turned = np.array((x, z, -y))
        boxes[item.name] = [turned.min(axis=1).tolist(), turned.max(axis=1).tolist()]
    return boxes


def play(armature, frames):
    """Check contact at every keyed frame and record where each part is."""
    places = {}
    for frame in frames:
        bpy.context.scene.frame_set(frame)
        check_contact(armature)
        places[frame / FPS] = bounds()
    return places


def flatten():
    """Swap painted wear for the plain colour that glTF can carry."""
    for material in bpy.data.materials:
        tree = material.node_tree
        shader = tree.nodes["Principled BSDF"]
        plain = {
            "Base Color": material.diffuse_color,
            "Roughness": material.roughness,
            "Metallic": material.metallic,
        }
        for name, value in plain.items():
            for link in shader.inputs[name].links:
                tree.links.remove(link)
            shader.inputs[name].default_value = value
        for link in shader.inputs["Normal"].links:
            tree.links.remove(link)


def still(scene, name, frame, place, aim, lens):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.clip_start = 0.01
    eye = bpy.data.objects.new(name, data)
    eye.location = place
    eye.rotation_euler = (
        (Vector(aim) - eye.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.collection.objects.link(eye)

    scene.camera = eye
    scene.frame_set(frame)
    scene.render.filepath = str(OUT / f"{name}.png")
    bpy.ops.render.render(write_still=True)


def stills(scene, subject, views):
    world.lights(scene)
    if subject == "kestrel":
        bpy.data.objects["Sun"].rotation_euler = (radians(55), 0, radians(-70))
        bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -1.63))
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 40
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1000, 640
    for view, setup in views.items():
        still(scene, f"{subject}-{view}", *setup)


def export(subject, with_stills):
    make, views = SUBJECTS[subject]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 0, 40

    places = play(make(), KESTREL_KEYS if subject == "kestrel" else ARM_KEYS)
    (OUT / f"{subject}.json").write_text(json.dumps(places))
    scene.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / f"{subject}.blend"))
    if with_stills:
        stills(scene, subject, views)
        bpy.ops.wm.open_mainfile(filepath=str(OUT / f"{subject}.blend"))

    flatten()
    path = OUT / f"{subject}.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_apply=True)
    print("RIG", subject, len(places[0.0]), "parts", path.stat().st_size // 1000, "kB")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("subjects", nargs="+", choices=SUBJECTS)
    parser.add_argument("--stills", action="store_true")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])

    OUT.mkdir(parents=True, exist_ok=True)
    for subject in options.subjects:
        export(subject, options.stills)


if __name__ == "__main__":
    main()
