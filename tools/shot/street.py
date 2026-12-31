"""A street corner with a fruit stall: the subject that proves each style.

It holds plain shapes and plain colours. A style in `style.py` decides what the
shapes are made of. Distances are in metres, with the lens on the side of -Y.
"""

from itertools import pairwise
from math import cos, pi, radians, sin
from random import Random

import bpy
from mathutils import Vector

FPS = 24
FRAMES = 48


def swatch(name, color, rough=0.6, metallic=0.0, scan="", glow=0.0):
    """A plain material. `scan` names the photographed surface it stands for."""
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.roughness = rough
    material.metallic = metallic
    material["scan"] = scan
    material["glow"] = glow
    return material


class Block:
    """Put named shapes under one root."""

    def __init__(self, name):
        self.root = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(self.root)

    def keep(self, name, material, bevel):
        item = bpy.context.object
        item.name = name
        item.parent = self.root
        item.data.materials.append(material)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        if bevel:
            rim = item.modifiers.new("Bevel", "BEVEL")
            rim.width, rim.segments = bevel, 3
        return item

    def box(self, name, size, place, material, bevel=0.015, turn=(0, 0, 0)):
        bpy.ops.mesh.primitive_cube_add(
            size=1, location=place, rotation=turn, scale=size
        )
        return self.keep(name, material, bevel)

    def pole(self, name, radius, ends, material, bevel=0.0, top=None):
        """A cylinder or a cone between two points."""
        low, high = Vector(ends[0]), Vector(ends[1])
        along = high - low
        bpy.ops.mesh.primitive_cone_add(
            vertices=32,
            radius1=radius,
            radius2=radius if top is None else top,
            depth=along.length,
            location=(low + high) / 2,
            rotation=along.to_track_quat("Z", "Y").to_euler(),
        )
        bpy.ops.object.shade_auto_smooth(angle=radians(40))
        return self.keep(name, material, bevel)

    def ball(self, name, radius, place, material, detail=3):
        bpy.ops.mesh.primitive_ico_sphere_add(
            subdivisions=detail, radius=radius, location=place
        )
        bpy.ops.object.shade_smooth()
        return self.keep(name, material, 0)


def ground(block):
    road = swatch("Road", (0.11, 0.115, 0.125), 0.85, scan="asphalt_02")
    walk = swatch("Pavement", (0.46, 0.44, 0.41), 0.8, scan="concrete_pavement")
    kerb = swatch("Kerb", (0.56, 0.55, 0.52), 0.8, scan="concrete_pavement")
    line = swatch("Road paint", (0.8, 0.78, 0.7), 0.7)
    block.box("Road slab", (8, 6, 0.5), (0, 0, -0.25), road, 0.02)
    block.box("Pavement slab", (8, 3.7, 0.14), (0, 1.15, 0.07), walk, 0.02)
    for index in range(8):
        place = (-3.5 + index, -0.78, 0.08)
        block.box(f"Kerb {index}", (0.985, 0.18, 0.17), place, kerb, 0.025)
    for index in range(4):
        block.box(
            f"Dash {index}", (1.1, 0.13, 0.008), (-3 + index * 2, -2.1, 0.004), line, 0
        )


def stall(block):
    """The stall: a counter, a back wall, a striped awning and a swinging sign."""
    wall = swatch(
        "Teal wood", (0.055, 0.3, 0.29), 0.5, scan="distressed_painted_planks"
    )
    frame = swatch("Dark wood", (0.2, 0.09, 0.04), 0.6, scan="brown_planks_03")
    inside = swatch("Inside wall", (0.62, 0.42, 0.22), 0.7, scan="brown_planks_03")
    red = swatch("Red canvas", (0.62, 0.05, 0.035), 0.85)
    cream = swatch("Cream canvas", (0.85, 0.75, 0.56), 0.85)
    board = swatch("Sign face", (0.85, 0.52, 0.06), 0.45)
    steel = swatch("Steel", (0.45, 0.46, 0.47), 0.35, 1.0)

    block.box("Back", (3.2, 0.1, 2.5), (0, 2.5, 1.39), inside)
    for side in (-1, 1):
        block.box(f"Side {side}", (0.1, 1.7, 2.5), (side * 1.6, 1.7, 1.39), wall)
        block.box(f"Post {side}", (0.12, 0.12, 2.6), (side * 1.6, 0.85, 1.44), frame)
        block.pole(
            f"Strut {side}",
            0.018,
            ((side * 1.55, 0.8, 1.95), (side * 1.55, -0.1, 2.2)),
            steel,
        )
    block.box("Counter front", (3.1, 0.08, 0.86), (0, 0.86, 0.57), wall)
    block.box("Counter top", (3.36, 0.75, 0.07), (0, 1.02, 1.03), frame)
    for index in range(9):
        block.box(
            f"Batten {index}",
            (0.03, 0.03, 0.8),
            (-1.4 + index * 0.35, 0.81, 0.57),
            wall,
            0.008,
        )
    block.box("Roof", (3.5, 2.0, 0.1), (0, 1.75, 2.72), frame)
    for index in range(2):
        block.box(
            f"Shelf {index}", (2.9, 0.3, 0.04), (0, 2.3, 1.45 + index * 0.45), frame
        )

    slope = (radians(17), 0, 0)
    for index in range(10):
        color = red if index % 2 else cream
        across = -1.62 + index * 0.36
        block.box(
            f"Awning {index}",
            (0.36, 1.25, 0.03),
            (across, 0.35, 2.47),
            color,
            0.008,
            slope,
        )
        block.box(
            f"Valance {index}", (0.35, 0.025, 0.22), (across, -0.25, 2.18), color, 0.01
        )

    sign = block.box("Sign", (0.86, 0.04, 0.32), (0, 0, -0.2), board, 0.02)
    hinge = bpy.data.objects.new("Sign hinge", None)
    bpy.context.scene.collection.objects.link(hinge)
    hinge.parent = block.root
    hinge.location = (0.9, -0.29, 2.08)
    sign.parent = hinge
    for frame in range(-1, FRAMES + 2):
        hinge.rotation_euler.x = radians(14) * sin(2 * pi * frame / FRAMES)
        hinge.keyframe_insert("rotation_euler", index=0, frame=frame)


def goods(block, random):
    crate = swatch("Crate", (0.5, 0.3, 0.13), 0.75, scan="brown_planks_03")
    fruit = {
        "Orange": swatch("Orange", (0.85, 0.24, 0.015), 0.42),
        "Lime": swatch("Lime", (0.22, 0.42, 0.03), 0.4),
        "Plum": swatch("Plum", (0.2, 0.02, 0.07), 0.35),
        "Lemon": swatch("Lemon", (0.88, 0.62, 0.03), 0.42),
    }
    trays = [
        ("Orange", (-1.1, 0.35, 0.14)),
        ("Lime", (-0.35, 0.35, 0.14)),
        ("Lemon", (-1.05, 0.98, 1.07)),
        ("Plum", (-0.3, 0.98, 1.07)),
        ("Orange", (0.45, 0.98, 1.07)),
    ]
    for tray, (name, corner) in enumerate(trays):
        x, y, z = corner
        for side in (-1, 1):
            long = (0.62, 0.02, 0.2)
            block.box(
                f"Crate {tray} long {side}",
                long,
                (x, y + side * 0.2, z + 0.1),
                crate,
                0.004,
            )
            block.box(
                f"Crate {tray} end {side}",
                (0.02, 0.4, 0.2),
                (x + side * 0.31, y, z + 0.1),
                crate,
                0.004,
            )
        for index in range(28):
            column, row, layer = index % 5, index // 5 % 3, index // 15
            spot = Vector(
                (-0.24 + column * 0.12, -0.13 + row * 0.13, 0.08 + layer * 0.1)
            )
            spot += Vector(random.uniform(-0.014, 0.014) for _ in range(3))
            radius = random.uniform(0.054, 0.064)
            block.ball(
                f"{name} {tray} {index}", radius, Vector(corner) + spot, fruit[name]
            )

    glass = [(0.12, 0.3, 0.12), (0.4, 0.13, 0.03), (0.1, 0.2, 0.42), (0.7, 0.6, 0.4)]
    jars = [swatch(f"Jar {index}", tone, 0.15) for index, tone in enumerate(glass)]
    for shelf in range(2):
        for index in range(11):
            x = -1.25 + index * 0.25 + random.uniform(-0.03, 0.03)
            z = 1.47 + shelf * 0.45
            tall = random.uniform(0.16, 0.3)
            block.pole(
                f"Jar {shelf} {index}",
                0.065,
                ((x, 2.3, z), (x, 2.3, z + tall)),
                random.choice(jars),
                0.02,
            )


def furniture(block):
    iron = swatch("Green iron", (0.03, 0.09, 0.07), 0.4, 0.0)
    lamp = swatch("Lamp glass", (1, 0.72, 0.38), 0.3, glow=6)
    seat = swatch("Blue paint", (0.05, 0.16, 0.42), 0.45)
    block.pole(
        "Lamp foot", 0.14, ((2.7, -0.35, 0.14), (2.7, -0.35, 0.5)), iron, 0.02, 0.08
    )
    block.pole("Lamp post", 0.05, ((2.7, -0.35, 0.5), (2.7, -0.35, 3.3)), iron)
    block.pole(
        "Lamp bowl", 0.09, ((2.7, -0.35, 3.3), (2.7, -0.35, 3.62)), lamp, 0.02, 0.16
    )
    block.pole(
        "Lamp cap", 0.22, ((2.7, -0.35, 3.62), (2.7, -0.35, 3.8)), iron, 0.01, 0.03
    )
    block.pole("Stool seat", 0.19, ((1.15, 0.1, 0.66), (1.15, 0.1, 0.71)), seat, 0.015)
    for index in range(4):
        turn = pi / 4 + index * pi / 2
        foot = (1.15 + 0.2 * cos(turn), 0.1 + 0.2 * sin(turn), 0.14)
        head = (1.15 + 0.12 * cos(turn), 0.1 + 0.12 * sin(turn), 0.67)
        block.pole(f"Stool leg {index}", 0.016, (foot, head), seat)


def tree(block, random):
    bark = swatch("Bark", (0.19, 0.12, 0.075), 0.9, scan="bark_brown_02")
    leaf = swatch("Leaves", (0.12, 0.27, 0.045), 0.6)
    pot = swatch("Terracotta", (0.55, 0.2, 0.09), 0.8)
    soil = swatch("Soil", (0.07, 0.045, 0.03), 0.95)
    block.pole("Pot", 0.27, ((-2.7, 0.55, 0.14), (-2.7, 0.55, 0.68)), pot, 0.02, 0.38)
    block.pole("Soil", 0.34, ((-2.7, 0.55, 0.62), (-2.7, 0.55, 0.69)), soil)
    joints = [
        (-2.7, 0.55, 0.6),
        (-2.62, 0.57, 1.2),
        (-2.75, 0.6, 1.8),
        (-2.7, 0.62, 2.5),
    ]
    for index, ends in enumerate(pairwise(joints)):
        block.pole(
            f"Trunk {index}", 0.075 - index * 0.015, ends, bark, 0, 0.06 - index * 0.015
        )
    for index in range(9):
        spot = Vector(
            (random.gauss(0, 0.36), random.gauss(0, 0.3), random.gauss(0, 0.28))
        )
        crown = block.ball(
            f"Crown {index}",
            random.uniform(0.36, 0.52),
            Vector((-2.7, 0.62, 2.65)) + spot,
            leaf,
            4,
        )
        crown["foliage"] = True


def build():
    """Build the corner. Returns its root, which every part hangs from."""
    random = Random(7)
    block = Block("Street")
    ground(block)
    stall(block)
    goods(block, random)
    furniture(block)
    tree(block, random)
    # The road's surface, where a floor outside the block has to meet it.
    block.root["ground"] = 0.0
    return block.root
