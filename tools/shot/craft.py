"""Build the film Kestrel: nose toward -Y, Z up, metres.

It keeps the outline and joints of the web model and adds what a close camera
needs: armour in separate plates, machinery below it, and worn finishes.
"""

import math
from itertools import pairwise
from random import Random

import bpy
import numpy as np
from shot import gear
from shot.finishes import aircraft
from shot.plume import exhaust
from shot.rig import HINGE, drive, joint, rig
from shot.surface import Shell, airfoil, body, divide, normals

FUSELAGE = body(
    [
        (-4.45, 0.16, 0.12, -0.24, 2.2),
        (-4.0, 0.52, 0.36, -0.2, 2.4),
        (-3.0, 1.0, 0.66, -0.12, 2.8),
        (-1.6, 1.34, 1.0, -0.04, 3.2),
        (0.2, 1.56, 1.24, 0.0, 3.4),
        (2.2, 1.6, 1.12, 0.02, 3.4),
        (3.9, 1.2, 0.66, 0.06, 3.0),
    ]
)
CANOPY = body(
    [
        (-2.75, 0.3, 0.1, 0.27, 2.2),
        (-2.1, 0.72, 0.62, 0.36, 2.2),
        (-1.1, 0.98, 1.06, 0.5, 2.3),
        (-0.2, 1.0, 1.12, 0.55, 2.4),
        (0.75, 0.84, 0.86, 0.55, 2.6),
    ]
)
SPINE = body(
    [
        (0.5, 0.86, 0.66, 0.6, 3.0),
        (1.6, 0.8, 0.66, 0.52, 3.0),
        (3.0, 0.52, 0.46, 0.36, 2.8),
        (4.1, 0.26, 0.22, 0.24, 2.4),
    ]
)
NACELLE = body(
    [
        (-0.62, 1.16, 1.16, 0.0, 2.0),
        (-0.3, 1.24, 1.26, 0.0, 2.4),
        (0.6, 1.32, 1.4, 0.0, 3.2),
        (2.0, 1.28, 1.34, 0.0, 3.2),
        (3.2, 1.12, 1.14, 0.0, 2.6),
        (3.75, 1.0, 1.0, 0.0, 2.0),
    ],
    1.47,
)
DUCT = body(
    [
        (-0.63, 1.1, 1.1, 0.0, 2.0),
        (-0.45, 1.0, 1.0, 0.0, 2.0),
        (0.1, 0.98, 0.98, 0.0, 2.0),
    ],
    1.47,
)
NOZZLE = body(
    [
        (3.6, 0.96, 0.96, 0.0, 2.0),
        (4.0, 0.9, 0.9, 0.0, 2.0),
        (4.45, 0.68, 0.68, 0.0, 2.0),
    ],
    1.47,
)
WING = airfoil(
    [
        (1.9, 0.0, 1.62, 0.08, 0.17),
        (3.0, 0.42, 1.72, 0.09, 0.13),
        (4.4, 0.98, 1.88, 0.1, 0.09),
        (5.5, 1.44, 2.06, 0.11, 0.05),
    ]
)
FLAP = airfoil(
    [(2.05, 1.6, 2.14, 0.08, 0.05), (4.7, 1.91, 2.3, 0.1, 0.03)],
)
FIN = airfoil(
    [
        (0.0, -1.2, 0.72, 0.0, 0.1),
        (0.8, -0.2, 0.98, 0.0, 0.07),
        (1.7, 0.72, 1.3, 0, 0.03),
    ]
)
PETALS = 16
# Where the fan turns along Y: close behind the lip, so a side view still sees it.
FAN = -0.28
# A wheel bay is (start u, end u, half width in v) on the belly.
NOSE_BAY = (0.2, 0.405, 0.04)
MAIN_BAY = (0.25, 0.62, 0.05)
FIN_ROOT = np.array([1.5, 2.75, 0.62])
FIN_LEAN = math.radians(62)


def tilted_fin(u, v):
    """The fin lies flat as an airfoil, then stands up on the engine."""
    flat = FIN(u, v)
    x, z = flat[..., 0], flat[..., 2]
    lean_x = x * math.cos(FIN_LEAN) - z * math.sin(FIN_LEAN)
    lean_z = x * math.sin(FIN_LEAN) + z * math.cos(FIN_LEAN)
    return np.stack([lean_x, flat[..., 1], lean_z], axis=-1) + FIN_ROOT


def core(shell, surface, mirror=False, bay=None):
    """The dark structure seen through the gaps, open where a wheel bay is."""
    areas = [(0, 1, 0, 1)]
    if bay:
        start, end, width = bay
        areas = [(0, start, 0, 1), (start, end, width, 1 - width), (end, 1, 0, 1)]
    for area in areas:
        shell.plate(surface, area, "structure", 0, -0.045, 0, mirror)


def thin_core(shell, surface, mirror):
    """The structure inside a wing or a fin.

    It is set in by a share of the thickness. A fixed depth would bring it out
    through the other side near the tip and the trailing edge.
    """

    def inside(u, v):
        return 0.8 * surface(u, v) + 0.2 * surface(u, 1 - v)

    shell.plate(inside, (0, 1, 0, 1), "structure", 0, 0, 0, mirror)


def armour(shell, surface, areas, sizes, finish, sides=(False,), thin=False):
    """Plate the areas. `finish` picks a material name from a plate's area.

    `thin` skin has no room behind it for hatches, louvers or deep folds.
    """
    fold = 0.004 if thin else 0.03
    random = shell.random
    # Hand-fitted panels never leave the same gap twice.
    fit = Random(len(areas))
    for area in areas:
        for plate in divide(random, surface, area, *sizes):
            kind = random.uniform(0.13, 1) if thin else random.random()
            gap = fit.uniform(0.0015, 0.0065)
            for mirror in sides:
                if kind < 0.03:
                    hatch(shell, surface, plate, finish(plate), mirror)
                    continue
                if kind < 0.06:
                    louvers(shell, surface, plate, mirror)
                    continue
                lift = 0.022 if kind > 0.82 else 0.004 * random.random()
                coat = finish(plate)
                shell.plate(
                    surface,
                    plate,
                    coat,
                    gap,
                    lift,
                    depth=lift + fold,
                    mirror=mirror,
                )
                shell.rivets(surface, plate, coat, lift, mirror)


def hatch(shell, surface, area, finish, mirror):
    """A panel with a small access door. An open bay reads as a lost panel."""
    u0, u1, v0, v1 = area
    left, right = u0 + 0.3 * (u1 - u0), u1 - 0.3 * (u1 - u0)
    low, high = v0 + 0.25 * (v1 - v0), v1 - 0.25 * (v1 - v0)
    shell.plate(surface, (left, right, low, high), "slate", 0.008, mirror=mirror)

    rim = (
        (u0, left, v0, v1),
        (right, u1, v0, v1),
        (left, right, v0, low),
        (left, right, high, v1),
    )
    for side in rim:
        shell.plate(surface, side, finish, gap=0, mirror=mirror)


def louvers(shell, surface, area, mirror):
    u0, u1, v0, v1 = area
    edges = np.linspace(u0, u1, 8)
    for start, end in pairwise(edges):
        shell.plate(surface, (start, end, v0, v1), "steel", 0.024, -0.012, 0.03, mirror)


def flat_text(name, words, height):
    """Words as a flat mesh, starting at the origin."""
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = words
    curve.size = height
    curve.fill_mode = "FRONT"

    draft = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(draft)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(draft.evaluated_get(depsgraph))
    bpy.data.objects.remove(draft)
    return mesh


def wrap(surface, corner, flat, mirror):
    """Lay flat points, in metres, on a surface from its (u, v) corner."""
    u, v = corner
    step = 1e-3
    here = surface(np.array(u), np.array(v))
    metre_u = step / np.linalg.norm(surface(np.array(u + step), np.array(v)) - here)
    metre_v = step / np.linalg.norm(surface(np.array(u), np.array(v + step)) - here)

    way = -1 if mirror else 1
    at_u = u + way * flat[:, 0] * metre_u
    at_v = v + flat[:, 1] * metre_v
    points = surface(at_u, at_v) + normals(surface, at_u, at_v) * 0.026
    return points * (way, 1, 1)


def lettering(name, words, surface, corner, height, joint, finish, mirror=False):
    """Stencil words on a surface. `corner` is the (u, v) where they start."""
    mesh = flat_text(name, words, height)
    flat = np.array([vertex.co[:2] for vertex in mesh.vertices])
    points = wrap(surface, corner, flat, mirror) - np.array(joint["at"])
    mesh.vertices.foreach_set("co", points.ravel())
    mesh.materials.clear()
    mesh.materials.append(finish)

    item = bpy.data.objects.new(name, mesh)
    item.parent = joint
    bpy.context.scene.collection.objects.link(item)


TAIL = body(
    [
        (3.9, 1.18, 0.64, 0.06, 3.0),
        (4.25, 0.98, 0.54, 0.08, 2.8),
        (4.6, 0.64, 0.38, 0.11, 2.4),
        (4.8, 0.36, 0.26, 0.13, 2.0),
    ]
)


def tail_cone(shell):
    """Close the fuselage behind the engines, down to the small power unit's outlet."""
    core(shell, TAIL)
    for start, end, finish in ((0, 0.45, "armour"), (0.45, 0.86, "slate")):
        for side in range(4):
            shell.plate(TAIL, (start, end, side / 4, (side + 1) / 4), finish)
    shell.plate(TAIL, (0.86, 1, 0, 1), "steel", 0, 0.008)
    shell.cap(TAIL, 0.93, -0.03, "structure", 1)


def hull(random, root, finishes):
    airframe = joint("Airframe", (0, 0, 0), root)
    shell = Shell(random)
    both = (False, True)

    core(shell, FUSELAGE, bay=NOSE_BAY)
    tail_cone(shell)
    shell.cap(FUSELAGE, 0, 0, "steel", -1)

    def colour(area):
        u, v = (area[0] + area[1]) / 2, (area[2] + area[3]) / 2
        under_glass = 0.23 < u < 0.6 and v > 0.4
        if v < 0.13 or under_glass:
            return "slate"
        return "accent" if 0.1 < u < 0.155 else "armour"

    bands = [
        (u0, u1, v0, v1)
        for u0, u1 in ((0, 0.1), (0.1, 0.155), (0.155, 0.55), (0.55, 1))
        for v0, v1 in ((0.13, 0.3), (0.3, 0.4), (0.4, 0.5))
    ]
    start, end, width = NOSE_BAY
    bands += [(0, 0.1, 0, 0.13), (0.1, 0.155, 0, 0.13), (0.155, start, 0, 0.13)]
    bands += [(start, end, width, 0.13), (end, 0.55, 0, 0.13), (0.55, 1, 0, 0.13)]
    armour(shell, FUSELAGE, bands, (1.5, 0.27), colour, both)

    core(shell, SPINE)
    shell.cap(SPINE, 0, -0.045, "structure", -1)
    shell.cap(SPINE, 1, -0.045, "structure", 1)
    armour(shell, SPINE, [(0, 1, 0.22, 0.42)], (1.2, 0.25), lambda _: "armour", both)
    louvers(shell, SPINE, (0.08, 0.36, 0.42, 0.58), False)
    louvers(shell, SPINE, (0.42, 0.7, 0.42, 0.58), False)
    shell.clutter(SPINE, (0.7, 1, 0.42, 0.58), 14, 0.11)

    machinery(shell, both)
    for mirror in both:
        shell.clutter(FUSELAGE, (0.62, 0.8, 0.05, 0.1), 5, 0.07, mirror)
    shell.build("Hull", airframe, finishes)
    cockpit(random, airframe, finishes)
    gear.doors(random, airframe, finishes, FUSELAGE, NOSE_BAY, "N")
    gear.leg(
        random,
        airframe,
        finishes,
        gear.Leg("N", (0, -2.6, -0.22), 1.28, 0.22, 1, steers=True),
    )
    lettering(
        "Number", "K-07", FUSELAGE, (0.27, 0.235), 0.34, airframe, finishes["stencil"]
    )
    lettering(
        "Number left",
        "K-07",
        FUSELAGE,
        (0.355, 0.235),
        0.34,
        airframe,
        finishes["stencil"],
        True,
    )
    return airframe


def machinery(shell, sides):
    """Pipes, probes and guns that break the smooth outline."""
    for mirror in sides:
        for offset in (0.0, 0.035, 0.07):
            path = [
                FUSELAGE(np.array(u), np.array(0.36 + offset))
                + normals(FUSELAGE, np.array(u), np.array(0.36 + offset)) * 0.03
                for u in (0.5, 0.58, 0.68, 0.8, 0.95)
            ]
            shell.pipe(path, 0.018, "steel" if offset else "heated", mirror)
        gun = [(0.52, y, -0.3) for y in (-1.9, -2.6, -3.1, -3.55)]
        shell.pipe(gun, 0.042, "structure", mirror)
        shell.pipe(
            [(0.52, y, -0.3) for y in (-3.5, -3.65, -3.8)], 0.056, "heated", mirror
        )
        shell.pipe(
            [(0.52, y, -0.3) for y in (-1.2, -1.6, -2.1)], 0.095, "slate", mirror
        )
        shell.block(FUSELAGE, 0.09, 0.27, (0.26, 0.05, 0.02), "lamp", 0.0, mirror)
        for u in (0.3, 0.42, 0.72, 0.86):
            shell.block(FUSELAGE, u, 0.33, (0.22, 0.1, 0.045), "slate", 0.0, mirror)
    shell.pipe([(0.13, y, -0.2) for y in (-4.3, -4.7, -5.15)], 0.012, "steel")
    shell.pipe([(0, 1.9, 0.8), (0, 2.02, 1.05), (0, 2.18, 1.34)], 0.011, "structure")


def cockpit(random, airframe, finishes):
    pivot = joint(
        "Canopy",
        (0, 0.75, 0.7),
        airframe,
        (0.3, 0, 0),
        "-42 * smoothstep(0, 1, canopy)",
    )
    shell = Shell(random)
    shell.plate(CANOPY, (0, 1, 0.2, 0.8), "glass", 0, 0, 0.012)
    for u in (0.02, 0.27, 0.62, 0.97):
        shell.plate(CANOPY, (u - 0.013, u + 0.013, 0.2, 0.8), "slate", 0, 0.02, 0.05)
    for v in (0.215, 0.785):
        shell.plate(CANOPY, (0, 1, v - 0.022, v + 0.022), "slate", 0, 0.024, 0.06)
    shell.plate(CANOPY, (0, 0.27, 0.488, 0.512), "slate", 0, 0.018, 0.04)
    shell.build("Canopy frame", pivot, finishes)

    pilot = Shell(random)
    hood = body(
        [
            (-2.25, 0.3, 0.06, 0.34, 2.6),
            (-1.95, 0.56, 0.3, 0.38, 2.6),
            (-1.6, 0.66, 0.5, 0.42, 2.8),
            (-1.44, 0.68, 0.52, 0.43, 2.8),
        ]
    )
    pilot.plate(hood, (0, 1, 0, 1), "structure", 0, 0, 0.02)
    pilot.cap(hood, 0.94, -0.012, "slate", 1)
    for x in (-0.19, 0, 0.19):
        screen = [(0, 0.07), (0.012, 0.07), (0.012, 0)]
        pilot.turned(screen, (x, -1.49, 0.53), (0, 1, 0), "lamp", 4)
    helmet = body(
        [
            (-1.2, 0.05, 0.05, 0.82, 2),
            (-1.14, 0.2, 0.22, 0.83, 2),
            (-1.0, 0.28, 0.32, 0.84, 2),
            (-0.86, 0.22, 0.26, 0.85, 2),
            (-0.8, 0.05, 0.05, 0.85, 2),
        ]
    )
    pilot.plate(helmet, (0, 1, 0, 1), "helmet", 0, 0, 0)
    pilot.plate(helmet, (0.05, 0.48, 0.28, 0.72), "visor", 0, 0.012, 0.012)
    torso = body(
        [
            (-1.18, 0.3, 0.16, 0.54, 2.6),
            (-0.98, 0.54, 0.3, 0.56, 2.6),
            (-0.8, 0.46, 0.3, 0.56, 2.6),
        ]
    )
    pilot.plate(torso, (0, 1, 0, 1), "suit", 0, 0, 0)
    seat = body(
        [
            (-0.78, 0.46, 0.7, 0.62, 4),
            (-0.66, 0.5, 0.76, 0.62, 4),
            (-0.56, 0.4, 0.6, 0.62, 4),
        ]
    )
    pilot.plate(seat, (0, 1, 0, 1), "structure", 0, 0, 0)
    pilot.cap(seat, 0, 0, "suit", -1)
    pilot.build("Pilot", airframe, finishes)


def engine(random, airframe, finishes, side):
    mirror = side < 0
    pod = joint(f"Engine{side}", (side * 1.47, 1.1, 0), airframe)
    shell = Shell(random)
    core(shell, NACELLE, mirror, MAIN_BAY)

    def colour(area):
        if area[1] <= 0.07:
            return "steel"
        middle = (area[2] + area[3]) / 2
        if 0.18 < (area[0] + area[1]) / 2 < 0.25:
            return "accent"
        return "slate" if middle < 0.16 or middle > 0.84 else "armour"

    start, end, width = MAIN_BAY
    lengths = ((0.07, 0.18), (0.18, start), (start, end), (end, 1))
    bands = [(*u, *v) for u in lengths for v in ((0.16, 0.5), (0.5, 0.84))]
    for u in lengths:
        low = width if u == (start, end) else 0
        bands += [(*u, low, 0.16), (*u, 0.84, 1 - low)]
    armour(shell, NACELLE, bands, (1.4, 0.27), colour, (mirror,))
    shell.plate(NACELLE, (0, 0.07, 0, 1), "steel", 0, 0.012, 0.05, mirror)
    inside_out(shell, DUCT, "slate", mirror)
    shell.clutter(NACELLE, (0.65, 0.95, 0.9, 0.98), 12, 0.12, mirror)

    # Without a bulkhead the burner shines forward and out of the plate gaps.
    shell.cap(NOZZLE, 0, -0.01, "structure", -1, mirror)
    shell.build(f"Nacelle{side}", pod, finishes)
    outlet = nozzle(random, pod, finishes, side)

    fan = joint(
        f"Intake{side}", (side * 1.47, FAN, 0), pod, turn=f"{side * 360} * spin"
    )
    rotor(random, finishes, fan, side)

    name = "R" if side > 0 else "L"
    gear.doors(random, pod, finishes, NACELLE, MAIN_BAY, name, mirror)
    gear.leg(
        random,
        pod,
        finishes,
        gear.Leg(name, (side * 1.47, 1.95, -0.28), 1.17, 0.3, -1),
    )
    return outlet


def burn(side):
    """One engine's share of the thrust. The outer one pushes harder in a turn."""
    return f"clamp(throttle - {side * 0.2} * yaw, 0, 1)"


def nozzle(random, pod, finishes, side):
    """Petals that open with thrust, on a ring that points the jet.

    Returns the joint at the outlet, where the exhaust begins.
    """
    mirror = side < 0
    middle = (side * 1.47, 3.6, 0)
    tip = joint(f"Nozzle tip{side}", middle, pod, (HINGE, 0, 0), "11 * pitch")
    ring = joint(f"Nozzle{side}", middle, tip, (0, 0, HINGE), "-13 * yaw")

    throat = Shell(random)
    throat.cap(NOZZLE, 0.08, -0.05, f"burn{side}", 1, mirror)
    throat.build(f"Throat{side}", ring, finishes)

    def lining(u, v):
        return NOZZLE(u, 1 - np.asarray(v))

    for index in range(PETALS):
        start, end = index / PETALS, (index + 1) / PETALS
        root = NOZZLE(np.array(0.0), np.array((start + end) / 2)) * (side, 1, 1)
        out = (root - np.array(middle)) / np.linalg.norm(root - np.array(middle))
        hinge = (-out[2] * HINGE, 0, out[0] * HINGE)
        turn = f"-9 * smoothstep(0.3, 1, {burn(side)})"
        pivot = joint(f"Petal{side}.{index}", root, ring, hinge, turn)

        petal = Shell(random)
        petal.plate(NOZZLE, (0, 1, start, end), "heated", 0.022, 0, 0.03, mirror)
        # Each lining runs under its neighbours, so an open nozzle has no gaps.
        under = (0, 1, 1 - end - 0.02, 1 - start + 0.02)
        petal.plate(lining, under, "charred", 0, 0.012 + 0.003 * (index % 2), 0, mirror)
        petal.build(f"Petal plate{side}.{index}", pivot, finishes)
    return joint(f"Outlet{side}", (side * 1.47, 4.4, 0), ring)


def inside_out(shell, surface, finish, mirror):
    """Line a tube, facing its own axis."""

    def inward(u, v):
        return surface(u, 1 - np.asarray(v))

    shell.plate(inward, (0, 1, 0, 1), finish, 0, 0.012, 0, mirror)


def rotor(random, finishes, fan, side):
    shell = Shell(random)
    axis = np.array([side * 1.47, FAN, 0.0])
    for index in range(18):
        turn = 2 * math.pi * index / 18

        def blade(u, v, turn=turn):
            u, v = np.asarray(u, dtype=float), np.asarray(v, dtype=float)
            radius = 0.11 + 0.37 * u
            pitch = math.radians(28) + math.radians(34) * u
            across = (v - 0.5) * (0.1 + 0.07 * u)
            angle = turn + across * np.sin(pitch) / radius + 0.22 * u**2
            depth = across * np.cos(pitch)
            return axis + np.stack(
                [radius * np.cos(angle), depth, radius * np.sin(angle)], axis=-1
            )

        # Bare steel mirrors the dark duct and disappears in it.
        shell.plate(blade, (0, 1, 0, 1), "armour", 0, 0, 0.006)
    spinner = body(
        [
            (FAN - 0.3, 0.02, 0.02, 0, 2),
            (FAN - 0.22, 0.12, 0.12, 0, 2),
            (FAN - 0.08, 0.21, 0.21, 0, 2),
            (FAN + 0.07, 0.25, 0.25, 0, 2),
        ],
        side * 1.47,
    )
    shell.plate(spinner, (0, 1, 0, 1), "slate", 0, 0, 0)
    shell.plate(spinner, (0.45, 0.6, 0, 1), "accent", 0, 0.003, 0)
    behind = [(FAN + 0.14, 1, 1, 0, 2), (FAN + 0.2, 1, 1, 0, 2)]
    back = body(behind, side * 1.47)
    shell.cap(back, 0, 0, "structure", -1)
    shell.build(f"Fan{side}", fan, finishes)


def wing(random, airframe, finishes, side):
    mirror = side < 0
    pivot = joint(
        f"Sweep{side}",
        (side * 1.8, 0.87, 0.08),
        airframe,
        (0, 0, 0.3),
        f"{side * 24} * sweep",
    )
    shell = Shell(random)
    thin_core(shell, WING, mirror)

    def colour(area):
        if 0.42 <= area[2] and area[3] <= 0.58:
            return "steel"
        if 0.8 < (area[0] + area[1]) / 2 < 0.9:
            return "accent"
        return "armour" if area[2] >= 0.5 else "slate"

    armour(
        shell,
        WING,
        [
            (u0, u1, v0, v1)
            for u0, u1 in ((0, 0.4), (0.4, 0.8), (0.8, 0.9), (0.9, 1))
            for v0, v1 in ((0.03, 0.42), (0.42, 0.58), (0.58, 0.97))
        ],
        (0.85, 0.17),
        colour,
        (mirror,),
        thin=True,
    )
    shell.cap(WING, 1, 0.0, "slate", 1, mirror)
    # The nose points down the Y axis, so the pilot's right is the side below zero.
    lens = "starboard" if mirror else "port"
    shell.block(WING, 0.985, 0.5, (0.09, 0.11, 0.02), "structure", 0.0, mirror)
    shell.block(WING, 0.985, 0.5, (0.045, 0.055, 0.035), lens, 0.0, mirror)
    for u in (0.16, 0.42, 0.68):
        shell.block(WING, u, 0.1, (0.09, 0.42, 0.09), "slate", 0.0, mirror)
    shell.build(f"Wing{side}", pivot, finishes)

    hinge = joint(
        f"Flap{side}",
        (side * 3.3, 1.75, 0.09),
        pivot,
        (0.3, side * 0.035, side * 0.002),
        f"-35 * flaps + {side * 20} * bank",
    )
    flap = Shell(random)
    # Motion blur spreads the sky in a wider seam into a pale square.
    for half in ((0, 0.499), (0.501, 1)):
        flap.plate(FLAP, (*half, 0, 1), "armour", 0, 0, 0, mirror)
        flap.rivets(FLAP, (*half, 0.55, 0.95), "armour", 0, mirror)
    flap.build(f"Flap plate{side}", hinge, finishes)


def fin(random, airframe, finishes, side):
    mirror = side < 0
    lean = (side * HINGE * math.cos(FIN_LEAN), 0, HINGE * math.sin(FIN_LEAN))
    pivot = joint(f"Fin{side}", FIN_ROOT * (side, 1, 1), airframe, lean, "-10 * yaw")
    shell = Shell(random)
    thin_core(shell, tilted_fin, mirror)

    def colour(area):
        return "accent" if (area[0] + area[1]) / 2 > 0.72 else "armour"

    armour(
        shell,
        tilted_fin,
        [
            (u0, u1, v0, v1)
            for u0, u1 in ((0, 0.72), (0.72, 1))
            for v0, v1 in ((0.03, 0.5), (0.5, 0.97))
        ],
        (0.7, 0.2),
        colour,
        (mirror,),
        thin=True,
    )
    shell.cap(tilted_fin, 1, 0, "slate", 1, mirror)
    shell.build(f"Fin plate{side}", pivot, finishes)


def kestrel(jets=False):
    """Build and rig the aircraft. Returns its root and its controls.

    `jets` adds the exhaust, which only Cycles can draw.
    """
    finishes = aircraft()
    for side in (1, -1):
        finishes[f"burn{side}"] = finishes["burn"].copy()

    random = Random(7)
    root = joint("Kestrel", (0, 0, 0))
    airframe = hull(random, root, finishes)
    lighters = []
    for side in (1, -1):
        # Both sides draw the same plates, so the seams mirror.
        outlet = engine(Random(21), airframe, finishes, side)
        wing(Random(33), airframe, finishes, side)
        fin(Random(45), airframe, finishes, side)
        if jets:
            lighters.append(exhaust(outlet, side, burn(side)))

    controls = rig(root)
    armature = controls.id_data
    emission = 'nodes["Principled BSDF"].inputs["Emission Strength"].default_value'
    for side in (1, -1):
        throat = finishes[f"burn{side}"].node_tree
        drive(throat, emission, -1, armature, f"14 * {burn(side)}")
    for ignite in lighters:
        ignite(armature)
    return root, controls
