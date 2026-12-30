"""A pilot's gloved arm on a control stick, skinned to one armature.

The stick leads. The arm follows its grip by IK, and every fingertip follows a
target on the grip, so contact holds however the stick moves. The hand hangs
fingers down (-Z) with the palm toward +Y and the thumb toward +X.
"""

from itertools import pairwise
from math import radians
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise
from shot.finishes import controls, glove, sleeve
from shot.surface import Shell

SOURCE = Path("dist/assets/human/human_base_meshes_bundle.blend")
HAND = "Hand  - Realistic"

# The scan marks each finger bone with a face set, from the knuckle out.
FINGERS = {
    "Index": (19, 16, 3),
    "Middle": (18, 15, 4),
    "Ring": (17, 14, 5),
    "Little": (13, 12, 11),
}
THUMB = (23, 22, 21)
KNUCKLE = 0.021
WRIST = Vector((0, 0.002, 0.022))
ELBOW = Vector((-0.004, 0, 0.275))
SHOULDER = Vector((0.27, -0.03, 0.375))
PALM = Vector((0, 1, 0))

GRIP = Vector((0.0, 0.044, -0.084))
GRIP_RADIUS = 0.0165
REACH = GRIP_RADIUS + 0.0095
STICK_PIVOT = Vector((-0.24, 0.044, -0.084))


def import_hand():
    """The base mesh, smoothed so that nails and tendons do not show."""
    with bpy.data.libraries.load(str(SOURCE.resolve())) as (_, wanted):
        wanted.objects = [HAND]
    hand = wanted.objects[0]
    hand.name = "Glove"
    hand.asset_clear()
    hand.parent = None
    hand.matrix_world.identity()
    hand.modifiers.clear()
    bpy.context.scene.collection.objects.link(hand)
    return hand


def finger_joints(mesh):
    """Knuckle, two joints and tip of every finger, from the face sets."""
    sets = mesh.attributes[".sculpt_face_set"].data
    corners = {}
    for face in mesh.polygons:
        corners.setdefault(sets[face.index].value, set()).update(face.vertices)

    def middle(indices):
        points = [mesh.vertices[index].co for index in indices]
        return sum(points, Vector()) / len(points)

    joints = {}
    for name, (first, second, third) in {**FINGERS, "Thumb": THUMB}.items():
        near = middle(corners[first] & corners[second])
        far = middle(corners[second] & corners[third])
        away = (far - near).normalized()
        tip = max(corners[third], key=lambda index: mesh.vertices[index].co.dot(away))
        base = middle(corners[first])
        root = base + (base - near).normalized() * KNUCKLE
        end = far + away * (mesh.vertices[tip].co - far).dot(away)
        joints[name] = [root, near, far, end - away * 0.004]

    joints["Thumb"][0] = Vector((0.03, 0.013, -0.024))
    joints["Thumb"][1] = middle(corners[THUMB[0]])
    return joints


def tailor(hand, joints):
    """Turn skin into a glove: thickness, folds at the joints and a seam."""
    subdivide = hand.modifiers.new("Subdivide", "SUBSURF")
    subdivide.levels = 3
    relax = hand.modifiers.new("Relax", "SMOOTH")
    relax.factor, relax.iterations = 0.5, 24
    evaluated = hand.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = bpy.data.meshes.new_from_object(evaluated)
    hand.modifiers.clear()
    hand.data = mesh

    count = len(mesh.vertices)
    points, normals = np.empty(count * 3), np.empty(count * 3)
    mesh.vertices.foreach_get("co", points)
    mesh.vertices.foreach_get("normal", normals)
    points, normals = points.reshape(-1, 3), normals.reshape(-1, 3)

    folds = np.zeros(count)
    for chain in joints.values():
        for before, at, after in zip(chain, chain[1:3], chain[2:], strict=False):
            way = np.array((after - before).normalized())
            offset = points - np.array(at)
            along = offset @ way
            near = np.linalg.norm(offset, axis=1) < 0.02
            folds += near * np.exp(-((along / 0.0065) ** 2)) * np.cos(along * 1900)
    rough = np.array([noise.fractal(Vector(point) * 60, 1, 2, 3) for point in points])
    facing = normals @ np.array(PALM)
    seam = np.exp(-(((facing - 0.1) / 0.09) ** 2))

    lift = 0.0017 + 0.00045 * folds * (1 - 0.5 * facing) + 0.0006 * rough
    strap = np.clip((0.011 - np.abs(points[:, 2] - 0.021)) / 0.0015, 0, 1)
    lift += 0.0005 * seam + 0.0016 * strap
    mesh.vertices.foreach_set("co", (points + normals * lift[:, None]).ravel())
    store(mesh, "facing", facing)
    store(mesh, "strap", strap)
    store(mesh, "seam", np.exp(-(((facing - 0.08) / 0.03) ** 2)))
    store(mesh, "rest", points)
    trim(mesh, 0.068)
    mesh.materials.clear()
    mesh.materials.append(glove())
    mesh.shade_smooth()


def trim(mesh, height):
    """Cut the glove open inside the sleeve."""
    draft = bmesh.new()
    draft.from_mesh(mesh)
    hidden = [vertex for vertex in draft.verts if vertex.co.z > height]
    bmesh.ops.delete(draft, geom=hidden, context="VERTS")
    draft.to_mesh(mesh)
    draft.free()


def store(mesh, name, values):
    vector = np.ndim(values) == 2
    layer = mesh.attributes.new(name, "FLOAT_VECTOR" if vector else "FLOAT", "POINT")
    layer.data.foreach_set("vector" if vector else "value", np.ravel(values))


def bend(t):
    """The sleeve's centre line, rounded at the elbow."""
    start, end = WRIST + Vector((0, 0, 0.028)), SHOULDER
    if t < 0.5:
        blend = start.lerp(ELBOW, t * 2)
    else:
        blend = ELBOW.lerp(end, t * 2 - 1)
    soft = max(0.0, 1 - abs(t - 0.5) / 0.14)
    inner = (start.lerp(ELBOW, 0.8) + ELBOW.lerp(end, 0.2)) / 2
    return blend.lerp(inner, 0.5 * soft**2)


def fabric_sleeve():
    """A flight-suit sleeve, gathered at the cuff and folded at the elbow."""
    rows, columns = 220, 120
    steps = np.linspace(0, 1, rows)
    line = np.array([bend(t) for t in steps])
    ways = np.gradient(line, axis=0)
    ways /= np.linalg.norm(ways, axis=1, keepdims=True)
    across = np.cross(ways, (0, 1, 0))
    across /= np.linalg.norm(across, axis=1, keepdims=True)
    other = np.cross(across, ways)

    widths = np.interp(
        steps, [0, 0.03, 0.05, 0.12, 0.5, 1], [0.042, 0.043, 0.041, 0.047, 0.055, 0.066]
    )
    points = []
    for row, t in enumerate(steps):
        crease = 0.35 + np.exp(-(((t - 0.5) / 0.13) ** 2)) + np.exp(-t / 0.08)
        hem = min(1.0, t / 0.06)
        for angle in np.arange(columns) * 2 * np.pi / columns:
            spoke = np.cos(angle) * across[row] + np.sin(angle) * other[row]
            spot = Vector((t * 18, 0.8 * np.cos(angle), 0.8 * np.sin(angle)))
            fold = 1 - 2 * abs(noise.noise(spot)) - 0.6 * abs(noise.noise(spot * 2.3))
            radius = widths[row] + 0.0075 * hem * crease * (fold - 0.5)
            points.append(line[row] + spoke * radius)

    faces = [
        (
            row * columns + column,
            (row + 1) * columns + column,
            (row + 1) * columns + (column + 1) % columns,
            row * columns + (column + 1) % columns,
        )
        for row in range(rows - 1)
        for column in range(columns)
    ]
    mesh = bpy.data.meshes.new("Sleeve")
    mesh.from_pydata(points, [], faces)
    store(mesh, "rest", np.array(points))
    mesh.materials.append(sleeve())
    mesh.shade_smooth()
    item = bpy.data.objects.new("Sleeve", mesh)
    bpy.context.scene.collection.objects.link(item)

    thick = item.modifiers.new("Cloth", "SOLIDIFY")
    thick.thickness = 0.0016
    return item


def wrap(name, chain):
    """Lay a finger's last two joints on the grip, each as far as it reaches."""
    radius = REACH + (0.007 if name == "Index" else 0)
    lengths = [(tail - head).length for head, tail in pairwise(chain)]
    start = chain[0] - GRIP
    distance = np.hypot(start.y, start.z)
    angle = np.arctan2(start.z, start.y)

    angles = []
    for length in lengths:
        turn = (distance**2 + radius**2 - length**2) / (2 * distance * radius)
        angle += np.arccos(np.clip(turn, -1, 1))
        distance = radius
        angles.append(angle)
    across = chain[0].x * 0.94
    return [
        GRIP + Vector((across, radius * np.cos(angle), radius * np.sin(angle)))
        for angle in angles[1:]
    ]


class Bones:
    """Collect edit bones by name, then leave edit mode."""

    def __init__(self, armature):
        self.armature = armature
        bpy.context.view_layer.objects.active = armature
        bpy.ops.object.mode_set(mode="EDIT")
        self.items = armature.data.edit_bones

    def add(self, name, head, tail, parent=None, facing=PALM, deform=True):
        bone = self.items.new(name)
        bone.head, bone.tail = head, tail
        bone.align_roll(facing)
        bone.use_deform = deform
        if parent:
            bone.parent = self.items[parent]


def skeleton(joints):
    armature = bpy.data.objects.new("Arm rig", bpy.data.armatures.new("Arm rig"))
    armature.show_in_front = True
    bpy.context.scene.collection.objects.link(armature)
    bones = Bones(armature)

    palm = Vector((0, 0.002, -0.075))
    up = Vector((0.05, 0, 0))
    bones.add("Stick", STICK_PIVOT, STICK_PIVOT + up * 2, deform=False)
    bones.add("Palm target", WRIST, palm, "Stick", deform=False)
    trigger = GRIP + Vector((0.05, 0, -GRIP_RADIUS))
    bones.add("Trigger", trigger, trigger - up * 0.6, "Stick", deform=False)

    bones.add("Upper arm", SHOULDER, ELBOW)
    bones.add("Forearm", ELBOW, WRIST, "Upper arm")
    bones.add("Hand", WRIST, palm, "Forearm")
    for name, chain in joints.items():
        add_finger(bones, name, chain)

    bpy.ops.object.mode_set(mode="OBJECT")
    return armature


def add_finger(bones, name, chain):
    """Three bones from the knuckle out, and the target on the grip."""
    parent = "Hand"
    facing = Vector((-0.45, 0.8, -0.4)) if name == "Thumb" else PALM
    for index, (head, tail) in enumerate(pairwise(chain), 1):
        bones.add(f"{name} {index}", head, tail, parent, facing)
        parent = f"{name} {index}"

    target = f"{name} target"
    if name == "Thumb":
        tip = GRIP + Vector((0.064, REACH * 0.92, 0.004))
        along = Vector((0.015, 0, 0))
        bones.add(target, tip, tip + along, "Stick", deform=False)
        return

    joint, tip = wrap(name, chain)
    inward = GRIP - (joint + tip) / 2
    inward.x = 0
    holder = "Trigger" if name == "Index" else "Stick"
    bones.add(target, joint, tip, holder, inward, deform=False)


def follow(armature, bone, target, length):
    solver = armature.pose.bones[bone].constraints.new("IK")
    solver.target, solver.subtarget = armature, target
    solver.chain_count = length
    solver.iterations = 200


def match(armature, bone, target):
    turn = armature.pose.bones[bone].constraints.new("COPY_ROTATION")
    turn.target, turn.subtarget = armature, target


def limit(bone, axis, low, high):
    setattr(bone, f"use_ik_limit_{axis}", True)
    setattr(bone, f"ik_min_{axis}", radians(low))
    setattr(bone, f"ik_max_{axis}", radians(high))


def constrain(armature, joints):
    """Joints bend only the way a hand does, and only as far."""
    bones = armature.pose.bones
    follow(armature, "Forearm", "Palm target", 2)
    match(armature, "Hand", "Palm target")

    for name in joints:
        for index in (1, 2, 3):
            bone = bones[f"{name} {index}"]
            bone.lock_ik_y = True
            limit(bone, "x", -12, (88, 105, 75)[index - 1])
            if index == 1:
                spread = 35 if name == "Thumb" else 14
                limit(bone, "z", -spread, spread)
            else:
                bone.lock_ik_z = True
        if name == "Thumb":
            follow(armature, "Thumb 3", "Thumb target", 3)
            continue
        # The target places the last joint and lays the end bone on the grip.
        follow(armature, f"{name} 2", f"{name} target", 2)
        match(armature, f"{name} 3", f"{name} target")

    trigger = bones["Trigger"]
    trigger.rotation_mode = bones["Stick"].rotation_mode = "XYZ"
    squeeze = trigger.constraints.new("LIMIT_ROTATION")
    squeeze.owner_space = "LOCAL"
    squeeze.use_limit_x, squeeze.min_x, squeeze.max_x = True, radians(-14), 0
    travel = bones["Stick"].constraints.new("LIMIT_ROTATION")
    travel.owner_space = "LOCAL"
    for axis in "xz":
        setattr(travel, f"use_limit_{axis}", True)
        setattr(travel, f"min_{axis}", radians(-18))
        setattr(travel, f"max_{axis}", radians(18))


def bind(armature, item):
    """Weight a mesh to the nearest bones by heat, and check every vertex."""
    bpy.ops.object.select_all(action="DESELECT")
    item.select_set(True)
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    # glTF carries four bones per vertex, so Blender must show the same four.
    bpy.context.view_layer.objects.active = item
    bpy.ops.object.vertex_group_limit_total(limit=4)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    loose = sum(not vertex.groups for vertex in item.data.vertices)
    if loose:
        raise RuntimeError(f"{item.name}: {loose} vertices have no bone")


def attach(armature, item, bone):
    """Hang a rigid mesh, made in world space, from a bone."""
    item.parent = armature
    item.parent_type = "BONE"
    item.parent_bone = bone
    rest = armature.data.bones[bone]
    tip = rest.matrix_local.copy()
    tip.translation = rest.tail_local
    item.matrix_parent_inverse = tip.inverted()


def grip_profile():
    """The stick's outline: a flared foot, finger grooves and a head."""
    along = np.linspace(-0.062, 0.055, 60)
    grooves = 0.0011 * np.cos((along + 0.045) * 2 * np.pi / 0.0235)
    body = [(x, GRIP_RADIUS + bump) for x, bump in zip(along, grooves, strict=True)]
    foot = [(-0.09, 0), (-0.09, 0.027), (-0.078, 0.028), (-0.07, 0.022)]
    head = [(0.06, 0.02), (0.066, 0.0235), (0.1, 0.0245), (0.108, 0.021), (0.109, 0)]
    return foot + body + head


def stick(random, armature):
    finishes = controls()
    origin = np.array(GRIP)
    along = np.array((1.0, 0, 0))

    shell = Shell(random)
    shell.turned(grip_profile(), origin, along, "rubber", 64)
    shaft = [(-0.24, 0), (-0.24, 0.012), (-0.09, 0.012), (-0.09, 0)]
    shell.turned(shaft, origin, along, "steel", 32)
    boot = [
        (-0.25 + 0.012 * step, 0.058 - 0.0072 * step + 0.004 * (step % 2))
        for step in range(7)
    ]
    shell.turned(boot, origin, along, "rubber", 48)
    for spot, finish, size in (
        ((0.109, 0.008, 0.004), "accent", 0.0055),
        ((0.109, -0.009, -0.006), "steel", 0.0045),
    ):
        button = [(0, size * 1.3), (0.002, size * 1.3), (0.002, size), (0.006, size)]
        shell.turned([*button, (0.007, 0)], origin + spot, along, finish, 24)
    attach(armature, shell.make("Stick grip", finishes), "Stick")

    trigger = Shell(random)
    lever = origin + (0, 0, -GRIP_RADIUS - 0.004)
    path = [lever + (x, 0, z) for x, z in ((0.052, 0.004), (0.036, -0.002), (0.02, 0))]
    trigger.pipe(path, 0.0045, "accent")
    attach(armature, trigger.make("Trigger lever", finishes), "Trigger")


def arm(random):
    """Build the arm, glove and stick. Returns the armature."""
    hand = import_hand()
    joints = finger_joints(hand.data)
    tailor(hand, joints)
    cloth = fabric_sleeve()
    armature = skeleton(joints)
    bind(armature, hand)
    bind(armature, cloth)
    constrain(armature, joints)
    stick(random, armature)
    return armature
