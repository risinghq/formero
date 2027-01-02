"""A shell's fireball, simulated: thrown fuel that burns, climbs and leaves soot.

The shape of a burst comes from what starts it. Here that is a handful of fuel
lumps thrown out of the crater at uneven speeds, so the fire grows as tongues of
different lengths. One round source would stay a ball for its whole life.
"""

from math import cos, exp, pi, sin
from pathlib import Path
from random import Random

import bpy
from mathutils import Vector
from shot import smoke
from shot.world import blend

CACHE = Path("dist/effects/burst")
SIZE = Vector((30, 30, 34))
VOXEL = 0.3
LENGTH = 90
# A shell bursts far faster than a frame. The bake's first frames, with all the
# fuel still in one round lump, would show as a dome.
SKIP = 3

# The thrown fuel slows at this rate each second, and pours for this many frames.
DRAG = 5.0
POUR = 7
JETS = 10
SKIMMING = 6

THICKNESS = 2.5
BRIGHTNESS = 4
CORE = 3
# How much brighter the fire burns in its first frames.
FLASH = (14, 6, 2.2, 1)
GREY = (0.34, 0.31, 0.28, 1)
SOOT = (0.07, 0.062, 0.055, 1)

# A blackbody this cool turns pink in the film's view transform, so the fire's
# colours are picked by eye.
EMBER = (1, 0.13, 0.01, 1)
FLAME = (1, 0.36, 0.05, 1)
HOT = (1, 0.5, 0.13, 1)


def jet(random, turn, lean, fastest):
    """The speed and radius of each lump in one jet of fuel, slowest first.

    The lumps shrink toward the tip and string out into a tongue. A lone lump
    that outran the rest would burn as a ball.
    """
    way = Vector((sin(lean) * cos(turn), sin(lean) * sin(turn), cos(lean)))

    lumps = []
    count = random.randint(4, 7)
    for step in range(count):
        share = (step + random.uniform(0.3, 1)) / count
        stray = Vector([random.gauss(0, 0.13) for _ in range(3)])
        radius = (1.05 - 0.7 * share) * random.uniform(0.7, 1.15)
        lumps.append(((way + stray) * fastest * share, radius))
    return lumps


def fuel_jets(random):
    """The lumps of every jet: a lopsided crown, and a low skirt round its foot.

    The skirt opens the fire wide and flat on the ground. It has its own random
    numbers, so changing it leaves the crown as it was.
    """
    lumps = []
    for index in range(JETS):
        # Most fuel leaves on one side.
        turn = random.gauss(0.8, 1.5) if index % 3 else random.uniform(0, 2 * pi)
        lean = random.uniform(0.05, 1.2)
        lumps += jet(random, turn, lean, 12 + 44 * random.random() ** 1.4)

    skirt = Random(11)
    for index in range(SKIMMING):
        turn = (index + skirt.uniform(-0.4, 0.4)) * 2 * pi / SKIMMING
        lumps += jet(skirt, turn, skirt.uniform(1.3, 1.5), skirt.uniform(22, 60))
    return lumps


def pour(lump, speed, fuel, last):
    """Send a lump on its way, burning less each frame until its fuel is out."""
    flow = lump.modifiers[0].flow_settings
    for frame in range(1, last + 2):
        second = (frame - 1) / 24
        lump.location = speed * (1 - exp(-DRAG * second)) / DRAG
        lump.location.z += 0.6
        lump.keyframe_insert("location", frame=frame)

        flow.fuel_amount = fuel * (1 - 0.5 * frame / last)
        flow.keyframe_insert("fuel_amount", frame=frame)
        flow.use_inflow = frame <= last
        flow.keyframe_insert("use_inflow", frame=frame)


def simulate(random, voxel):
    """Throw the fuel in the first frames, then let the air do the rest."""
    lumps = fuel_jets(random)
    for index, (speed, radius) in enumerate(lumps):
        lump = smoke.emitter(
            f"Fuel {index}",
            radius,
            (0, 0, 0),
            flow_type="BOTH",
            temperature=random.uniform(1.5, 3),
            density=random.uniform(0.4, 1.2),
            use_initial_velocity=True,
            velocity_factor=0.8,
            velocity_random=3,
        )
        last = POUR + random.randint(-3, 3)
        # Lean lumps turn to soot while rich ones beside them still burn.
        fuel = random.choice((0.5, 0.9, 1.6, 2.6))
        pour(lump, speed, fuel, last)

    box, air = smoke.domain(SIZE, voxel, LENGTH, CACHE)
    air.alpha = -0.02
    # Blender caps the lift of hot air at 5, which leaves the fire sitting where it
    # burst. Gravity scales the same lift, and here it pulls on nothing else.
    air.beta = 5
    bpy.context.scene.gravity = (0, 0, -180)
    air.vorticity = 0.4
    air.burning_rate = 0.12
    air.flame_smoke = 2.4
    air.flame_vorticity = 0.7
    air.flame_ignition, air.flame_max_temp = 1.5, 3.2

    air.noise_strength = 1.4
    air.use_dissolve_smoke = True
    air.dissolve_speed = 160
    smoke.bake(box)


def ignition(tree, first):
    """The flash as the fuel goes off: film clips to white, then sees the flames."""
    node = tree.nodes.new("ShaderNodeValue")
    for frame, power in enumerate(FLASH):
        node.outputs[0].default_value = power
        node.outputs[0].keyframe_insert("default_value", frame=first + frame)
    return node.outputs[0]


def fire_and_soot(first):
    """Shade the burst: flame in the hot pockets, soot from grey to black round it."""
    material = bpy.data.materials.new("Burst")
    tree = material.node_tree
    tree.nodes.clear()
    flame = smoke.grid(tree, "flame_noise")
    density = smoke.grid(tree, "density_noise")
    hot = smoke.ramp(tree, flame, 0.05, 0.6)

    # Starved pockets between the flames stay dark, or the fire is one even glow.
    fed = smoke.clumps(tree, 1.6, 0.36, 0.6)
    # Smoke hides the fire it surrounds, so air that burns well holds little of it.
    clear = smoke.scale(tree, smoke.scale(tree, hot, fed), 0.75)
    open_air = smoke.scale(tree, 1, clear, "SUBTRACT")
    solid = smoke.scale(tree, density, smoke.ramp(tree, density, 0.01, 0.12))
    solid = smoke.scale(tree, smoke.scale(tree, solid, open_air), THICKNESS)

    volume = tree.nodes.new("ShaderNodeVolumePrincipled")
    volume.inputs["Density Attribute"].default_value = ""
    volume.inputs["Anisotropy"].default_value = 0.3
    tree.links.new(solid, volume.inputs["Density"])
    # Fuel that burned badly leaves black soot beside smoke that is merely grey.
    patchy = smoke.clumps(tree, 5, 0.38, 0.62)
    tree.links.new(blend(tree, patchy, GREY, SOOT), volume.inputs["Color"])

    color = tree.nodes.new("ShaderNodeValToRGB")
    tree.links.new(flame, color.inputs[0])
    stops = color.color_ramp.elements
    stops[0].color, stops[1].color = EMBER, HOT
    stops.new(0.5).color = FLAME
    tree.links.new(color.outputs[0], volume.inputs["Emission Color"])
    fed = smoke.scale(tree, smoke.scale(tree, fed, 0.94), 0.06, "ADD")
    # Young fire is hottest. Uncapped all over, it burns out to one pale shape,
    # so only scattered cores burn white. The baked flame never passes 0.95.
    steady = smoke.scale(tree, flame, 0.5, "MINIMUM")
    core = smoke.scale(tree, smoke.ramp(tree, flame, 0.6, 0.9), CORE)
    core = smoke.scale(tree, core, smoke.clumps(tree, 3.5, 0.48, 0.64))
    steady = smoke.scale(tree, steady, core, "ADD")
    glow = smoke.scale(tree, smoke.scale(tree, hot, steady), fed)
    glow = smoke.scale(tree, glow, BRIGHTNESS)
    glow = smoke.scale(tree, glow, ignition(tree, first))
    tree.links.new(glow, volume.inputs["Emission Strength"])

    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(volume.outputs[0], output.inputs["Volume"])
    return material


def show(first):
    return smoke.cloud("Burst", CACHE, fire_and_soot(first), SIZE, first, LENGTH, SKIP)
