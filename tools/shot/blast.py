"""Shell strikes: simulated fire and dirt, thrown rock, and the light they give.

`simulate` bakes one strike to VDB files. `strike` plays those files in a shot
as often as it needs, each with its own time, place, size and turn.
"""

from dataclasses import dataclass
from math import cos, exp, pi, sin
from pathlib import Path
from random import Random

import bpy
from mathutils import Vector
from shot.flight import EYE, FPS
from shot.passes import use_light
from shot.world import blend, height

CACHE = Path("dist/effects/blast")
LENGTH = 78
SIZE = Vector((30, 30, 22))
VOXEL = 0.22
PUFFS = 9
GRAVITY = Vector((0, 0, -9.8))
# How far a puff settles, as a part of its box, and the frames it takes.
SETTLE = 0.2
SETTLED = 22
DUST = (0.8, 0.62, 0.46, 1)
EARTH = (0.6, 0.43, 0.3, 1)

# A blackbody this cool turns pink in the film's view transform, so the fire's
# two ends are picked by eye.
EMBER = (1, 0.2, 0.015, 1)
FLAME = (1, 0.5, 0.09, 1)


def ragged(flow):
    """Break the source into clumps, so what it pours has no smooth skin."""
    clumps = bpy.data.textures.get("Clumps") or bpy.data.textures.new(
        "Clumps", "CLOUDS"
    )
    clumps.noise_scale = 0.45
    clumps.contrast = 2.2
    flow.use_texture = True
    flow.noise_texture = clumps
    flow.texture_size = 1


@dataclass
class Strike:
    frame: int
    place: Vector
    size: float = 1.0
    turn: float = 0.0


def emitter(name, radius, place, kind, **settings):
    """A ball that pours smoke, fire or both into the simulation."""
    bpy.ops.mesh.primitive_ico_sphere_add(radius=radius, subdivisions=3, location=place)
    ball = bpy.context.object
    ball.name = name
    ball.hide_render = True

    ball.modifiers.new("Fluid", "FLUID").fluid_type = "FLOW"
    flow = ball.modifiers[0].flow_settings
    flow.flow_type, flow.flow_behavior = kind, "INFLOW"
    flow.surface_distance = 0.3
    flow.subframes = 3
    ragged(flow)
    for setting, value in settings.items():
        setattr(flow, setting, value)
    return ball


def burst(ball, first, last):
    """Let an emitter pour only between two frames."""
    flow = ball.modifiers[0].flow_settings
    for frame, on in ((first - 1, False), (first, True), (last, False)):
        flow.use_inflow = on
        flow.keyframe_insert("use_inflow", frame=frame)


def throw(ball, speed, first, last):
    """Move an emitter as a clod flies, shrinking as it sheds its dirt."""
    start = ball.location.copy()
    for frame in range(first, last + 1):
        time = (frame - first) / FPS
        ball.location = start + speed * time + GRAVITY * time**2 / 2
        ball.scale = [1 - 0.8 * (frame - first) / (last - first)] * 3
        ball.keyframe_insert("location", frame=frame)
        ball.keyframe_insert("scale", frame=frame)


def emitters(random):
    """A flash of fuel, a skirt of dirt, and jets of thrown earth."""
    core = emitter(
        "Fuel",
        1.5,
        (0, 0, 1.2),
        "BOTH",
        fuel_amount=1.7,
        temperature=2.2,
        density=1.2,
        use_initial_velocity=True,
        velocity_normal=5,
        velocity_coord=(0, 0, 9),
    )
    burst(core, 1, 8)

    skirt = emitter(
        "Dirt skirt",
        2.3,
        (0, 0, 0),
        "SMOKE",
        density=1.6,
        temperature=0.15,
        use_initial_velocity=True,
        velocity_normal=9,
        velocity_random=3,
    )
    skirt.scale.z = 0.3
    burst(skirt, 1, 8)

    for index in range(60):
        turn = random.uniform(0, 2 * pi)
        lean = random.uniform(0.02, 1.1)
        pace = random.uniform(5, 15) * (1 - 0.35 * lean)
        speed = Vector((cos(turn) * lean, sin(turn) * lean, 1)).normalized() * pace
        place = (cos(turn) * 1.1, sin(turn) * 1.1, 0.5)
        radius = 0.15 + 0.5 * random.random() ** 2
        jet = emitter(
            f"Jet {index}",
            radius,
            place,
            "SMOKE",
            density=random.uniform(0.3, 1.1),
            temperature=0.25,
            surface_distance=0.05,
            use_initial_velocity=True,
            velocity_factor=0.55,
            velocity_random=2,
        )
        last = random.randint(9, 20)
        burst(jet, 1, last)
        throw(jet, speed, 1, last)


def domain(size, voxel, length, folder):
    """The box of air that a simulation fills, standing on the ground."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, size.z / 2 - 0.4))
    box = bpy.context.object
    box.scale = size
    box.modifiers.new("Fluid", "FLUID").fluid_type = "DOMAIN"

    air = box.modifiers[0].domain_settings
    air.domain_type = "GAS"
    air.resolution_max = round(max(size) / voxel)
    # An adaptive box writes a wrong voxel size, which stretches the early frames.
    air.use_adaptive_domain = False
    air.use_noise = True
    air.noise_scale = 2
    air.cache_type = "ALL"
    air.cache_data_format = air.cache_noise_format = "OPENVDB"
    air.cache_directory = str(folder.resolve())
    air.cache_frame_start, air.cache_frame_end = 1, length
    return box, air


def bake(box):
    with bpy.context.temp_override(object=box, active_object=box):
        bpy.ops.fluid.bake_all()


def simulate(random, voxel):
    emitters(random)
    box, air = domain(SIZE, voxel, LENGTH, CACHE)
    air.vorticity = 0.55
    air.alpha = -0.15
    air.beta = 2.2
    air.noise_strength = 1.6
    air.burning_rate = 0.5
    air.flame_smoke = 1.4
    air.flame_vorticity = 0.6
    air.use_dissolve_smoke = True
    air.dissolve_speed = 95
    bake(box)


def grid(tree, name):
    node = tree.nodes.new("ShaderNodeAttribute")
    node.attribute_name = name
    return node.outputs["Fac"]


def scale(tree, first, second, operation="MULTIPLY"):
    node = tree.nodes.new("ShaderNodeMath")
    node.operation = operation
    for socket, value in zip(node.inputs, (first, second), strict=False):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value
    return node.outputs[0]


def ramp(tree, value, start, end):
    """Zero below `start`, one above `end`, smooth between."""
    node = tree.nodes.new("ShaderNodeMapRange")
    node.interpolation_type = "SMOOTHSTEP"
    node.inputs["From Min"].default_value = start
    node.inputs["From Max"].default_value = end
    tree.links.new(value, node.inputs["Value"])
    return node.outputs[0]


def clumps(tree, size, start, end):
    """Detail finer than the simulation, as one in a clump and zero between.

    It is laid in the world's metres, so a flattened cloud keeps round clumps.
    """
    place = tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1 / size
    noise.inputs["Detail"].default_value = 5
    tree.links.new(place, noise.inputs["Vector"])
    return ramp(tree, noise.outputs[0], start, end)


def inside(tree, box, margin=5, ragged=7):
    """One in the middle of a simulation, falling to zero in a ragged dome.

    Late in a strike the dust fills its box. A fade along the four sides would
    show the box. The dome is as wide as the shorter side and runs the length of
    the longer one.
    """
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    place = tree.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    tree.links.new(place, split.inputs[0])

    radius = min(box.x, box.y) / 2
    # Dust thins with height, so the dome is taller than it is wide.
    lift = scale(tree, split.outputs["Z"], 0.7)
    square = scale(tree, lift, lift)
    for axis, length in zip("XY", box, strict=False):
        off = scale(tree, split.outputs[axis], length / 2, "SUBTRACT")
        off = scale(tree, off, 0, "ABSOLUTE")
        off = scale(tree, off, length / 2 - radius, "SUBTRACT")
        off = scale(tree, off, 0, "MAXIMUM")
        square = scale(tree, square, scale(tree, off, off), "ADD")

    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.2
    noise.inputs["Detail"].default_value = 3
    tree.links.new(place, noise.inputs["Vector"])
    bite = scale(tree, noise.outputs[0], ragged)

    reach = scale(tree, square, 0.5, "POWER")
    gap = scale(tree, radius, scale(tree, reach, bite, "ADD"), "SUBTRACT")
    return ramp(tree, gap, 0, margin)


def smoke(name, color, thickness, box=SIZE, fire=0.0, edge=(0, 0.01), torn=0.0):
    """Dust or smoke of one colour, lit from inside where it burns.

    `box` is the size of its simulation. `edge` is the density where a billow
    begins and where it is solid. `torn` is the size in metres of the clumps
    that thin dust breaks into, or zero.
    """
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    tree.nodes.clear()
    volume = tree.nodes.new("ShaderNodeVolumePrincipled")
    volume.inputs["Density Attribute"].default_value = ""
    volume.inputs["Anisotropy"].default_value = 0.35
    density = grid(tree, "density_noise")
    # The solver leaves a soft haze round each billow. Cutting it gives an edge.
    solid = scale(tree, density, ramp(tree, density, *edge))
    solid = scale(tree, solid, inside(tree, box))
    if torn:
        solid = scale(tree, solid, clumps(tree, torn, 0.36, 0.62))
    tree.links.new(scale(tree, solid, thickness), volume.inputs["Density"])

    # Few bounces are traced, so the dust is paler than the ground it came from.
    # The thick of it carries wet earth and soot.
    dark = tuple(channel * 0.3 for channel in color[:3]) + (1,)
    tone = blend(tree, ramp(tree, density, 0.35, 1.5), color, dark)
    tree.links.new(tone, volume.inputs["Color"])
    volume.inputs["Emission Strength"].default_value = 0

    if fire:
        # Cold soot breaks the fire's surface, so bright cells show between dark ones.
        crust = clumps(tree, 2.4, 0.44, 0.6)
        flame = scale(tree, grid(tree, "flame_noise"), crust)
        # The fuel's first frames burn many times hotter and would show as a dome.
        flame = scale(tree, flame, 1, "MINIMUM")
        heat = blend(tree, flame, EMBER, FLAME)
        tree.links.new(heat, volume.inputs["Emission Color"])
        glow = scale(tree, scale(tree, flame, 3.2, "POWER"), fire)
        tree.links.new(glow, volume.inputs["Emission Strength"])

    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(volume.outputs[0], output.inputs["Volume"])
    return material


def cloud(name, folder, material, size, first, length):
    """Play a baked simulation from frame `first`, standing on its origin."""
    volume = bpy.data.volumes.new(name)
    volume.filepath = str((folder / "noise" / "fluid_noise_0001.vdb").resolve())
    volume.is_sequence = True
    volume.sequence_mode = "CLIP"
    volume.frame_start, volume.frame_duration = first, length
    volume.materials.append(material)

    holder = bpy.data.objects.new(name, None)
    item = bpy.data.objects.new(f"{name} volume", volume)
    item.parent = holder
    # Where clouds overlap, Cycles credits their flames to the cloud that a ray
    # entered first. One outside this light would cut black blocks out of the fire.
    use_light(bpy.context.scene, item, "fire")
    # A simulation counts from the corner of its box.
    item.location = (-size.x / 2, -size.y / 2, -0.4)
    for each in (holder, item):
        bpy.context.scene.collection.objects.link(each)
    return holder


def show(first):
    material = smoke("Blast", EARTH, 7, fire=90, edge=(0.08, 0.5))
    return cloud("Blast", CACHE, material, SIZE, first, LENGTH)


def copy_cloud(holder):
    """Another holder that plays the same volume."""
    twin = bpy.data.objects.new(holder.name, None)
    volume = holder.children[0].copy()
    volume.parent = twin
    for item in (twin, volume):
        bpy.context.scene.collection.objects.link(item)
    return twin


def settle(puff, first):
    """Sink a puff as it ages. Its smoke rises and would leave a hollow below."""
    puff.keyframe_insert("location", index=2, frame=first + 6)
    puff.location.z -= SETTLE * SIZE.z * puff.scale.z
    puff.keyframe_insert("location", index=2, frame=first + SETTLED)


def skirt(hit):
    """The dust that the shock rolls outward: small strikes round the large one.

    One strike pressed flat gives a pale slab that the smoke seems to float on.
    """
    random = Random(hit.frame)
    material = smoke("Skirt", EARTH, 4.5, edge=(0.03, 0.3))
    first = cloud("Skirt", CACHE, material, SIZE, hit.frame, LENGTH)
    puffs = [first] + [copy_cloud(first) for _ in range(PUFFS - 1)]

    for index, puff in enumerate(puffs):
        turn = 2 * pi * (index + random.uniform(-0.3, 0.3)) / PUFFS
        reach = random.uniform(3.2, 5.2) * hit.size
        x, y = hit.place.x + cos(turn) * reach, hit.place.y + sin(turn) * reach
        puff.location = (x, y, height(x, y))
        puff.scale = Vector((1.25, 1.25, 1)) * random.uniform(0.36, 0.6) * hit.size
        puff.rotation_euler.z = random.uniform(0, 2 * pi)
        settle(puff, hit.frame)


def flash(scene, strike):
    """The fire's own light on the ground, the rocks and the aircraft."""
    light = bpy.data.lights.new("Blast light", "POINT")
    light.color = (1, 0.52, 0.2)
    light.shadow_soft_size = 1.6 * strike.size
    lamp = bpy.data.objects.new("Blast light", light)
    # Smoke swallows a lamp at the fire's heart. This one stands above the dust,
    # on the side of the fire that the lens sees.
    ahead = (Vector(EYE) - strike.place).to_2d().normalized() * 5 * strike.size
    lamp.location = strike.place + Vector((*ahead, 6 * strike.size))
    lamp.visible_camera = False
    # It would light the smoke as a white dome. Cycles ignores the light's own
    # `volume_factor`.
    lamp.visible_volume_scatter = False
    scene.collection.objects.link(lamp)
    use_light(scene, lamp, "flash")

    for frame in range(-1, 29):
        light.energy = (
            0 if frame in (-1, 28) else 1e5 * strike.size**2 * exp(-frame / 9)
        )
        light.keyframe_insert("energy", frame=strike.frame + frame)


def spare(root):
    """Keep the blast lamps off the aircraft that flies ahead of the fire.

    A lamp stands on the lens's side of its fire, so it would light the nose of
    an aircraft that has the fire at its back.
    """
    spared = bpy.data.collections.new("Spared by blasts")
    for item in root.children_recursive:
        if item.type == "MESH":
            spared.objects.link(item)
    for link in spared.collection_objects:
        link.light_linking.link_state = "EXCLUDE"

    for item in bpy.data.objects:
        if item.type == "LIGHT" and item.name.startswith("Blast light"):
            item.light_linking.receiver_collection = spared


def fling(random, scene, strike, rocks, count):
    """Throw rocks out of the crater. Each falls, spins, and stays where it lands."""
    for _ in range(count):
        rock = bpy.data.objects.new("Thrown rock", random.choice(rocks))
        scene.collection.objects.link(rock)
        rock.scale = [(0.05 + 0.65 * random.random() ** 3) * strike.size] * 3
        turn, lean = random.uniform(0, 2 * pi), random.uniform(0.1, 1.1)
        speed = Vector((cos(turn) * lean, sin(turn) * lean, 1)).normalized()
        speed *= random.uniform(8, 25) * strike.size**0.5
        spin = Vector([random.uniform(-14, 14) for _ in range(3)])

        rock.hide_render = True
        rock.keyframe_insert("hide_render", frame=strike.frame - 1)
        rock.hide_render = False
        rock.keyframe_insert("hide_render", frame=strike.frame)
        for frame in range(LENGTH):
            time = frame / FPS
            spot = strike.place + speed * time + GRAVITY * time**2 / 2
            floor = height(spot.x, spot.y)
            rock.location = (spot.x, spot.y, max(spot.z, floor))
            rock.rotation_euler = spin * time
            rock.keyframe_insert("location", frame=strike.frame + frame)
            rock.keyframe_insert("rotation_euler", frame=strike.frame + frame)
            if frame and spot.z <= floor:
                break


def strike(random, scene, hit, rocks):
    """Play one strike: fire, dirt, light and thrown rock."""
    holder = show(hit.frame)
    holder.location = hit.place
    holder.scale = [hit.size] * 3
    holder.rotation_euler.z = hit.turn
    skirt(hit)
    flash(scene, hit)
    fling(random, scene, hit, rocks, 200)
