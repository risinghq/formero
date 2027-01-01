"""Dirt and dust thrown by a shell, computed for each point of air.

Thrown dirt flies free, so its place at any age follows from the speed it left
the crater with. The maths runs that backwards: it asks how fast dirt must have
left to be here now, and reads its density from a noise over those speeds. The
spikes grow, slow down and fall with no simulation, and all lead to one point.

Geometry nodes work each field out once a frame, on a grid of voxels. As a shader
the same noise runs at every step of every ray, and took 95% of the render.
"""

from math import cos, radians, sin
from pathlib import Path

import bpy
from shot.flight import FPS
from shot.passes import use_light

# Air slows the dirt: the share of its speed lost in a second.
DRAG = 1.7
GRAVITY = 9.8
SOOT = (0.2, 0.165, 0.135, 1)

# A blackbody this cool turns pink in the film's view transform, so the fire's
# colours are picked by eye.
EMBER = (1, 0.13, 0.01, 1)
FLAME = (1, 0.36, 0.05, 1)
HOT = (1, 0.5, 0.13, 1)

# Marks the object that bakes a cloud, and points to the cloud.
CLOUD = "cloud"


def smoke(name, color, growth, grain=1.3, burns=False):
    """A volume material that reads its density, and its heat, from voxels.

    `growth` is a driver for the size the cloud has grown to. The smoke is torn
    finer than the voxels by a pattern that grows along, `grain` tears to a unit.
    Without a growth it stays as soft as its voxels.
    """
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    tree.nodes.clear()

    def read(grid):
        node = tree.nodes.new("ShaderNodeAttribute")
        node.attribute_name = grid
        return node.outputs["Fac"]

    def add(first, second):
        node = tree.nodes.new("ShaderNodeAddShader")
        tree.links.new(first, node.inputs[0])
        tree.links.new(second, node.inputs[1])
        return node.outputs[0]

    density = read("density")
    if growth:
        density = tear(tree, density, growth, grain)
    # A scatter node absorbs nothing, so alone it makes any colour white.
    scatter = tree.nodes.new("ShaderNodeVolumeScatter")
    scatter.inputs["Anisotropy"].default_value = 0.3
    absorb = tree.nodes.new("ShaderNodeVolumeAbsorption")
    for part in (scatter, absorb):
        part.inputs["Color"].default_value = color
        tree.links.new(density, part.inputs["Density"])
    result = add(scatter.outputs[0], absorb.outputs[0])
    if burns:
        result = add(result, flames(tree, read("heat"), density))

    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(result, output.inputs["Volume"])
    return material


def tear(tree, density, growth, grain):
    """Cut a density by a fine noise. It runs only where the voxels hold smoke."""
    grown = tree.nodes.new("ShaderNodeValue")
    grown.outputs[0].driver_add("default_value").driver.expression = growth
    place = tree.nodes.new("ShaderNodeVectorMath")
    place.operation = "DIVIDE"
    here = tree.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    tree.links.new(here, place.inputs[0])
    tree.links.new(grown.outputs[0], place.inputs[1])

    fine = tree.nodes.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value = grain
    fine.inputs["Detail"].default_value = 3
    tree.links.new(place.outputs[0], fine.inputs["Vector"])
    cut = tree.nodes.new("ShaderNodeMapRange")
    cut.interpolation_type = "SMOOTHSTEP"
    for name, value in (
        ("From Min", 0.4),
        ("From Max", 0.6),
        ("To Min", 0.1),
        ("To Max", 1.7),
    ):
        cut.inputs[name].default_value = value
    tree.links.new(fine.outputs[0], cut.inputs["Value"])

    torn = tree.nodes.new("ShaderNodeMath")
    torn.operation = "MULTIPLY"
    tree.links.new(density, torn.inputs[0])
    tree.links.new(cut.outputs[0], torn.inputs[1])
    return torn.outputs[0]


def flames(tree, heat, density):
    """Fire: ember red where `heat` is low, pale yellow where it is one."""
    color = tree.nodes.new("ShaderNodeValToRGB")
    tree.links.new(heat, color.inputs[0])
    stops = color.color_ramp.elements
    stops[0].color, stops[1].color = EMBER, HOT
    stops.new(0.5).color = FLAME

    def multiply(first, second):
        node = tree.nodes.new("ShaderNodeMath")
        node.operation = "MULTIPLY"
        tree.links.new(first, node.inputs[0])
        if isinstance(second, bpy.types.NodeSocket):
            tree.links.new(second, node.inputs[1])
        else:
            node.inputs[1].default_value = second
        return node.outputs[0]

    fire = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(color.outputs[0], fire.inputs["Color"])
    glow = multiply(multiply(multiply(heat, heat), density), 3)
    tree.links.new(glow, fire.inputs["Strength"])
    return fire.outputs[0]


class Field:
    """Geometry nodes that fill a box with voxels, with short names for the maths."""

    def __init__(self, name):
        self.tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
        self.tree.interface.new_socket(
            "Volume", in_out="OUTPUT", socket_type="NodeSocketGeometry"
        )
        self.place = self.tree.nodes.new("GeometryNodeInputPosition").outputs[0]
        self.grids = {}

    def plug(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def sample(self, half, top, counts):
        """Sample every grid in a box that reaches `half` to each side and up to `top`.

        The box is a number that grows with the age of the cloud, so a young one
        gets small voxels and no time goes into empty air.
        """
        nodes, links = self.tree.nodes, self.tree.links
        low = nodes.new("ShaderNodeCombineXYZ")
        high = nodes.new("ShaderNodeCombineXYZ")
        for axis in "XY":
            self.plug(low.inputs[axis], self.math("MULTIPLY", half, -1))
            self.plug(high.inputs[axis], half)
        low.inputs["Z"].default_value = -2
        self.plug(high.inputs["Z"], top)

        volume = None
        for name, value in self.grids.items():
            cube = nodes.new("GeometryNodeVolumeCube")
            self.plug(cube.inputs["Density"], value)
            links.new(low.outputs[0], cube.inputs["Min"])
            links.new(high.outputs[0], cube.inputs["Max"])
            for axis, count in zip("XYZ", (counts[0], *counts), strict=True):
                cube.inputs[f"Resolution {axis}"].default_value = count
            if volume is None:
                volume = cube.outputs[0]
                continue

            pick = nodes.new("GeometryNodeGetNamedGrid")
            pick.inputs["Name"].default_value = "density"
            links.new(cube.outputs[0], pick.inputs["Volume"])
            store = nodes.new("GeometryNodeStoreNamedGrid")
            store.inputs["Name"].default_value = name
            links.new(volume, store.inputs["Volume"])
            links.new(pick.outputs["Grid"], store.inputs["Grid"])
            volume = store.outputs[0]
        links.new(volume, nodes.new("NodeGroupOutput").inputs[0])

    def coarsen(self, share):
        """Use this share of the voxels along every axis."""
        for node in self.tree.nodes:
            if node.bl_idname != "GeometryNodeVolumeCube":
                continue
            for axis in "XYZ":
                count = node.inputs[f"Resolution {axis}"]
                count.default_value = round(count.default_value * share)

    def clock(self, expression):
        """A number that Blender works out again at every frame."""
        node = self.tree.nodes.new("ShaderNodeValue")
        driver = node.outputs[0].driver_add("default_value").driver
        driver.expression = expression
        return node.outputs[0]

    def math(self, operation, first, second=0.0):
        node = self.tree.nodes.new("ShaderNodeMath")
        node.operation = operation
        self.plug(node.inputs[0], first)
        self.plug(node.inputs[1], second)
        return node.outputs[0]

    def vector(self, operation, first, second=None):
        node = self.tree.nodes.new("ShaderNodeVectorMath")
        node.operation = operation
        self.plug(node.inputs[0], first)
        if second is not None:
            self.plug(node.inputs[1], second)
        single = operation in ("LENGTH", "DOT_PRODUCT")
        return node.outputs["Value" if single else "Vector"]

    def lift(self, height):
        """A vector that points up."""
        node = self.tree.nodes.new("ShaderNodeCombineXYZ")
        self.plug(node.inputs["Z"], height)
        return node.outputs[0]

    def height(self, vector):
        node = self.tree.nodes.new("ShaderNodeSeparateXYZ")
        self.plug(node.inputs[0], vector)
        return node.outputs["Z"]

    def noise(self, place, scale, detail=4.0, seed=0.0):
        node = self.tree.nodes.new("ShaderNodeTexNoise")
        node.noise_dimensions = "4D"
        self.plug(node.inputs["Vector"], place)
        node.inputs["W"].default_value = seed
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        return node.outputs[0]

    def bend(self, place, seed):
        """Tilt and warp a place before it is given to a noise.

        Noise is built on an upright grid. On a pattern as large as the ball, the
        faces of that grid show as flat walls.
        """
        tilted = self.tree.nodes.new("ShaderNodeVectorRotate")
        tilted.rotation_type = "EULER_XYZ"
        tilted.inputs["Rotation"].default_value = (0.6 + seed, 0.5, seed * 0.7)
        self.plug(tilted.inputs["Vector"], place)
        moved = self.vector("ADD", tilted.outputs[0], (seed, seed * 0.7, seed * 0.3))

        swirl = self.tree.nodes.new("ShaderNodeTexNoise")
        swirl.inputs["Scale"].default_value = 1.7
        swirl.inputs["Detail"].default_value = 1
        self.plug(swirl.inputs["Vector"], moved)
        push = self.vector("SUBTRACT", swirl.outputs["Color"], (0.5, 0.5, 0.5))
        return self.vector("ADD", moved, self.vector("MULTIPLY", push, (0.7, 0.7, 0.7)))

    def stir(self, place, scale, distance, seed):
        """Push a place about by up to half of `distance`, as moving air would."""
        air = self.tree.nodes.new("ShaderNodeTexNoise")
        air.noise_dimensions = "4D"
        air.inputs["W"].default_value = seed
        air.inputs["Scale"].default_value = scale
        air.inputs["Detail"].default_value = 3
        self.plug(air.inputs["Vector"], place)
        push = self.vector("SUBTRACT", air.outputs["Color"], (0.5, 0.5, 0.5))
        moved = self.vector("SCALE", push)
        self.plug(moved.node.inputs["Scale"], distance)
        return self.vector("ADD", place, moved)

    def billows(self, place, scale):
        """One at the crown of each round billow, zero in the creases between."""
        node = self.tree.nodes.new("ShaderNodeTexVoronoi")
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = 2
        node.inputs["Roughness"].default_value = 0.45
        node.normalize = True
        self.plug(node.inputs["Vector"], place)
        return self.ramp(node.outputs["Distance"], 0.6, 0.05)

    def ramp(self, value, start, end, low=0.0, high=1.0):
        node = self.tree.nodes.new("ShaderNodeMapRange")
        node.interpolation_type = "SMOOTHSTEP"
        sockets = [node.inputs[name] for name in ("Value", "From Min", "From Max")]
        for socket, given in zip(sockets, (value, start, end), strict=True):
            self.plug(socket, given)
        node.inputs["To Min"].default_value = low
        node.inputs["To Max"].default_value = high
        return node.outputs[0]

    def product(self, *factors):
        result = factors[0]
        for factor in factors[1:]:
            result = self.math("MULTIPLY", result, factor)
        return result


def age(first):
    """Seconds since a frame, as a driver writes it."""
    return f"max(frame - {first} + 0.5, 0.5) / {FPS}"


def flown(hit):
    """Seconds of free flight that carry dirt as far as it has come through the air."""
    return f"(1 - exp(-{DRAG} * {age(hit.frame)})) / {DRAG}"


def spikes(hit):
    """Dark earth in jets of every length, fastest and thickest near upright."""
    field = Field("Spikes")
    seed = hit.frame * 3.7
    old = age(hit.frame)
    reach = field.clock(flown(hit))
    fallen = field.clock(
        f"{GRAVITY / DRAG} * ({old} - (1 - exp(-{DRAG} * {old})) / {DRAG})"
    )
    # Dirt packed tighter than this has an edge as hard as a solid's.
    thin = field.clock(f"min(1.3, (0.2 / (0.05 + {old}))**1.3) * exp(-{old} / 1.1)")

    # The air bends the spikes and mixes them into one cloud as they slow down.
    wander = field.clock(f"0.5 + 4 * {old}")
    stirred = field.stir(field.place, 0.16, wander, seed)
    risen = field.vector("ADD", stirred, field.lift(fallen))
    slowness = field.math("DIVIDE", 1.0, reach)
    launch = field.vector("SCALE", risen)
    field.plug(launch.node.inputs["Scale"], slowness)
    aim = field.vector("NORMALIZE", launch)
    speed = field.vector("LENGTH", launch)

    # Spikes of two widths grow only out of a few broad lobes. Spikes that grew
    # everywhere would stand evenly apart, like the feathers of a fan.
    lobes = field.ramp(field.noise(aim, 1.6, 1, seed), 0.34, 0.66)
    # One plume always stands over the crater, a little off upright. Without it
    # two lobes can leave a gap between them, and the dirt draws a neat V.
    lean = (0.3 * cos(seed), 0.3 * sin(seed), 0.95)
    middle = field.ramp(field.vector("DOT_PRODUCT", aim, lean), 0.84, 0.97, 0, 0.9)
    lobes = field.math("MAXIMUM", lobes, middle)
    thorns = field.ramp(field.noise(aim, 4.5, 4, seed + 5), 0.42, 0.75)
    needles = field.ramp(field.noise(aim, 14, 2, seed + 9), 0.5, 0.8)
    longer = field.math("ADD", field.product(thorns, 38), field.product(needles, 26))
    longer = field.product(field.math("ADD", longer, 12), lobes)
    upright = field.ramp(field.height(aim), 0.1, 0.95, 0.35, 1)
    column = field.ramp(field.height(aim), 0.7, 1, 0, 14)
    fastest = field.math("ADD", longer, field.product(thorns, 9))
    fastest = field.math("ADD", fastest, field.math("ADD", column, 7))
    fastest = field.product(fastest, upright, hit.size**0.5)

    tip = field.ramp(field.math("SUBTRACT", fastest, speed), 0, 8)
    clods = field.ramp(field.noise(launch, 0.42, 8, seed), 0.4, 0.64)
    field.grids["density"] = field.product(tip, clods, thin, 6.5 * (2 - hit.fuel))
    wide = hit.size**0.5
    farthest = f"90 * {flown(hit)} + 2"
    half = field.clock(f"{wide} * min(26, {farthest})")
    field.sample(half, field.clock(f"{wide} * min(34, {farthest})"), (230, 160))
    return field


def rolling(hit):
    """Pale dust that the shock lifts off the ground and pushes outward."""
    field = Field("Rolling dust")
    seed = hit.frame * 1.3
    old = age(hit.frame)
    # It outruns the fire, so it hides the foot of the ball from the first frames.
    front = field.clock(f"{8.5 * hit.size} * (1 - exp(-8 * {old})) + 1.2 * {old}")
    top = field.clock(f"{1.7 * hit.size} * (1 - exp(-6 * {old})) + 0.9 * {old}")
    thin = field.clock(f"2.6 / (1 + 2.2 * {old})")

    flat = field.vector("MULTIPLY", field.place, (1, 1, 0))
    out = field.vector("LENGTH", flat)
    ragged = field.ramp(field.noise(flat, 0.16, 4, seed), 0.3, 0.7, 0.45, 1.15)
    edge = field.math("DIVIDE", out, field.math("MULTIPLY", front, ragged))
    ring = field.ramp(edge, 1.0, 0.55)

    puffs = field.ramp(field.noise(field.place, 0.28, 6, seed), 0.3, 0.7, 0.1, 1.5)
    level = field.math("DIVIDE", field.height(field.place), top)
    under = field.ramp(field.math("DIVIDE", level, puffs), 1.0, 0.1)
    torn = field.ramp(field.noise(field.place, 0.7, 5, seed + 2), 0.32, 0.66)
    field.grids["density"] = field.product(ring, under, torn, thin)
    half = field.math("MULTIPLY", front, 1.15)
    field.sample(half, field.math("MULTIPLY", top, 1.5), (220, 70))
    return field


def landings(field, hit, flat, out, up):
    """Puffs where thrown dirt comes down: one landing in every cell of the ground."""
    cells = field.tree.nodes.new("ShaderNodeTexVoronoi")
    cells.voronoi_dimensions = "2D"
    cells.inputs["Scale"].default_value = 0.33
    field.plug(
        cells.inputs["Vector"],
        field.vector("ADD", flat, (hit.frame * 0.9, hit.frame * 0.9, 0)),
    )
    split = field.tree.nodes.new("ShaderNodeSeparateXYZ")
    field.plug(split.inputs[0], cells.outputs["Color"])

    landed = field.math("ADD", field.product(split.outputs["X"], 1.9), 0.25)
    since = field.math("SUBTRACT", field.clock(age(hit.frame)), landed)
    settled = field.math("MAXIMUM", since, 0)

    # Distance counts in cells, and a cell is three metres wide.
    spread = field.math("ADD", field.product(settled, 0.16), 0.05)
    close = field.ramp(field.math("DIVIDE", cells.outputs["Distance"], spread), 1, 0.3)
    risen = field.math("SUBTRACT", 1.0, field.math("POWER", 0.02, settled))
    tall = field.product(risen, field.math("ADD", split.outputs["Y"], 0.5), 1.5)
    puff = field.product(close, field.ramp(field.math("DIVIDE", up, tall), 1, 0.2))

    started = field.ramp(since, 0, 0.04)
    fading = field.math("POWER", 0.16, settled)
    reached = field.ramp(out, 15 * hit.size, 7 * hit.size)
    return field.product(puff, started, fading, reached, 1.6)


def kicked(hit):
    """Dust that jumps off the ground: a fast low skirt, then one puff per clod.

    The thrown clods come down for two seconds. Each cell of the pattern holds
    one landing, at its own place and its own time.
    """
    field = Field("Kicked dust")
    seed = hit.frame * 0.9
    old = age(hit.frame)
    size = hit.size
    front = field.clock(f"{15 * size} * (1 - exp(-4 * {old})) + 0.5")
    skirt_thin = field.clock(f"0.9 * exp(-{old} / 0.5)")

    flat = field.vector("MULTIPLY", field.place, (1, 1, 0))
    out = field.vector("LENGTH", flat)
    up = field.height(field.place)
    ragged = field.ramp(field.noise(flat, 0.3, 4, seed), 0.3, 0.7, 0.6, 1.1)
    edge = field.math("DIVIDE", out, field.math("MULTIPLY", front, ragged))
    ring = field.product(field.ramp(edge, 1, 0.9), field.ramp(edge, 0.35, 0.9))
    low = field.product(ragged, 0.9)
    skirt = field.product(ring, field.ramp(up, low, 0), skirt_thin)

    puffs = landings(field, hit, flat, out, up)
    torn = field.ramp(field.noise(field.place, 1.1, 5, seed + 2), 0.34, 0.62)
    field.grids["density"] = field.product(field.math("ADD", skirt, puffs), torn)
    field.sample(field.clock(f"{17 * size}"), field.clock("3.2"), (300, 36))
    return field


def masses(field, ball, seed):
    """Distance to the skin of a few uneven burning masses, negative inside.

    One round source always shows its outline, however rough its skin is.
    """
    nearest = None
    for index in range(5):
        turn = seed + index * 2.4
        middle = (0.55 * cos(turn), 0.55 * sin(turn), 0.5 * sin(1.7 * turn))
        size = 0.68 + 0.2 * sin(3 * seed + 1.9 * index)
        off = field.vector("SUBTRACT", ball, middle)
        skin = field.math("SUBTRACT", field.vector("LENGTH", off), size)
        if nearest is None:
            nearest = skin
            continue

        nearest = field.math("SMOOTH_MIN", nearest, skin)
        nearest.node.inputs[2].default_value = 0.2
    return nearest


def swollen(hit):
    """The radius a fireball has grown to, as a driver writes it."""
    old = age(hit.frame)
    grown = f"(4.6 * (1 - exp(-5 * {old})) + 1.1 * ({old})**0.7)"
    return f"{hit.size * hit.fuel} * {grown}"


def fireball(hit):
    """Burning fuel that swells, climbs, and cools from the outside in to soot.

    Its surface is pushed out in billows. They are laid on the ball's own scale,
    so they grow with it.
    """
    field = Field("Fireball")
    seed = hit.frame * 2.9
    old = age(hit.frame)
    radius = field.clock(swollen(hit))
    middle = field.clock(
        f"{hit.size * hit.fuel} * (2.6 * (1 - exp(-5 * {old})) + 3.4 * ({old})**0.8)"
    )
    # Packed early on, or the eye looks past the skin and its pattern blurs.
    thin = field.clock(f"2.8 / (1 + ({old} / 0.5)**2)")
    frayed = field.clock(f"0.05 + 0.5 * min({old}, 1.2)")
    cooled = field.clock(f"-0.16 + 0.34 * {old} + 0.2 * ({old})**2")
    rent = field.clock(f"0.3 + 0.22 * min({old}, 1)")

    off = field.vector("SUBTRACT", field.place, field.lift(middle))
    ball = field.vector("SCALE", off)
    field.plug(ball.node.inputs["Scale"], field.math("DIVIDE", 1.0, radius))
    # The foot is drawn in, as air rushes under a climbing fire.
    drawn = field.ramp(field.height(ball), 0.2, -1.1, 1, 1.2)
    skin = masses(field, ball, seed)
    skin = field.product(skin, drawn)

    bent = field.bend(ball, seed)
    lumps = field.noise(bent, 0.9, 2, seed)
    depth = field.math("MULTIPLY", skin, -1)
    billows = field.billows(bent, 2.1)
    curls = field.billows(bent, 5.2)
    beads = field.billows(bent, 12)
    depth = field.math("ADD", depth, field.product(billows, 0.34))
    depth = field.math("ADD", depth, field.product(curls, 0.17))
    depth = field.math("ADD", depth, field.product(beads, 0.07))
    # Uneven enough that no burst keeps the outline of a ball.
    depth = field.math("ADD", depth, field.product(lumps, 1.4))
    depth = field.math("SUBTRACT", depth, 1.02)

    body = field.ramp(depth, 0, frayed)
    # Holes open in the soot as it ages, and the thrown dirt shows through them.
    shred = field.math("SUBTRACT", field.noise(bent, 3.4, 5, seed), rent)
    torn = field.ramp(shred, -0.08, 0.14, 0.06, 1)
    field.grids["density"] = field.product(body, torn, thin)

    # Smoke this thick shows only its skin, so the skin itself carries the pattern:
    # hot veins between folds of soot, and dark creases between the billows.
    # The climb draws the fire out into tongues, which also joins its patches.
    flow = field.bend(field.vector("MULTIPLY", ball, (1.2, 1.2, 0.5)), seed)
    veins = field.ramp(field.noise(flow, 2.4, 8, seed + 3), 0.3, 0.66)
    folds = field.math("ADD", field.product(billows, 0.4), field.product(curls, 0.5))
    folds = field.math("ADD", folds, field.product(beads, 0.3))
    creased = field.math("SUBTRACT", folds, 0.05)
    heat = field.math("ADD", field.product(veins, creased, 0.95), depth)
    # The crown meets cold air first, and some of the fuel never burns well.
    crown = field.ramp(field.height(ball), -0.1, 1.2, 0, 0.34)
    starved = field.ramp(field.noise(flow, 1.3, 2, seed + 7), 0.42, 0.66, 0, 0.4)
    starved = field.product(starved, field.clock(f"min(1, 0.4 + 2 * {old})"))
    cooled = field.math("ADD", cooled, field.math("ADD", crown, starved))
    field.grids["heat"] = field.ramp(field.math("SUBTRACT", heat, cooled), 0.15, 1)
    half = field.math("MULTIPLY", radius, 1.7)
    field.sample(half, field.math("ADD", middle, half), (170, 170))
    return field


def fill(scene, hit, field, material, length):
    """Stand a cloud on the crater, and beside it the hidden object that bakes it."""
    # A small picture cannot show the finest voxels, and they take most of its time.
    field.coarsen(min(1, max(0.5, scene.render.resolution_percentage / 50)))
    name = field.tree.name
    cloud = bpy.data.objects.new(name, bpy.data.volumes.new(name))
    cloud.data.materials.append(material)
    use_light(scene, cloud, "fire")

    maker = bpy.data.objects.new(f"{name} maker", bpy.data.meshes.new(name))
    maker.modifiers.new(name, "NODES").node_group = field.tree
    maker.hide_render = maker.hide_viewport = True
    maker[CLOUD] = cloud
    maker["first"], maker["last"] = hit.frame, hit.frame + length - 1

    for item in (cloud, maker):
        item.location = hit.place
        item.rotation_euler.z = hit.turn + radians(20)
        scene.collection.objects.link(item)


def bake(scene, frame):
    """Work out every cloud of a frame, and show only those.

    The voxels go through a file because motion blur reads the scene at several
    moments, and live nodes would work out every cloud again at each of them.
    """
    scene.frame_set(frame)
    folder = Path(bpy.app.tempdir)
    for maker in [item for item in scene.objects if CLOUD in item]:
        cloud = maker[CLOUD]
        cloud.hide_render = not maker["first"] <= frame <= maker["last"]
        if cloud.hide_render:
            continue

        maker.hide_viewport = False
        bpy.context.view_layer.update()
        nodes = maker.evaluated_get(bpy.context.evaluated_depsgraph_get())
        baked = nodes.evaluated_geometry()
        path = folder / f"{cloud.name}-{frame:03}.vdb"
        baked.volume.grids.save(str(path))
        cloud.data.filepath = str(path)
        maker.hide_viewport = True


def throw(scene, hit, earth, dust):
    """The fire, the thrown dirt and the dust of one strike."""
    fire = smoke("Fireball", SOOT, swollen(hit), 7, burns=True)
    fill(scene, hit, fireball(hit), fire, 96)
    fill(scene, hit, spikes(hit), smoke("Spikes", earth, flown(hit)), 60)
    fill(scene, hit, rolling(hit), smoke("Rolling dust", dust, None), 96)
    fill(scene, hit, kicked(hit), smoke("Kicked dust", dust, None), 72)
