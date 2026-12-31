"""Dirt and dust thrown by a shell, computed for each point of air.

Thrown dirt flies free, so its place at any age follows from the speed it left
the crater with. The shader runs that backwards: it asks how fast dirt must have
left to be here now, and reads its density from a noise over those speeds. The
spikes grow, slow down and fall with no simulation, and all lead to one point.
"""

from math import radians

import bpy
from shot.flight import FPS
from shot.passes import use_light

# Air slows the dirt: the share of its speed lost in a second.
DRAG = 1.7
GRAVITY = 9.8
SOOT = (0.13, 0.105, 0.085, 1)

# A blackbody this cool turns pink in the film's view transform, so the fire's
# colours are picked by eye.
EMBER = (1, 0.13, 0.01, 1)
FLAME = (1, 0.36, 0.05, 1)
HOT = (1, 0.5, 0.13, 1)


class Field:
    """A volume material, with short names for the maths of its density."""

    def __init__(self, name, color):
        self.material = bpy.data.materials.new(name)
        self.tree = self.material.node_tree
        self.tree.nodes.clear()
        # A scatter node absorbs nothing, so alone it makes any colour white.
        scatter = self.tree.nodes.new("ShaderNodeVolumeScatter")
        scatter.inputs["Anisotropy"].default_value = 0.3
        absorb = self.tree.nodes.new("ShaderNodeVolumeAbsorption")
        both = self.tree.nodes.new("ShaderNodeAddShader")
        self.parts = (scatter, absorb)
        for part, socket in zip(self.parts, both.inputs, strict=True):
            part.inputs["Color"].default_value = color
            self.tree.links.new(part.outputs[0], socket)
        self.output = self.tree.nodes.new("ShaderNodeOutputMaterial")
        self.tree.links.new(both.outputs[0], self.output.inputs["Volume"])
        self.place = self.tree.nodes.new("ShaderNodeTexCoord").outputs["Object"]

    def plug(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def fill(self, density):
        for part in self.parts:
            self.plug(part.inputs["Density"], density)

    def burn(self, heat, strength):
        """Add fire: ember red where `heat` is low, pale yellow where it is one."""
        color = self.tree.nodes.new("ShaderNodeValToRGB")
        self.plug(color.inputs[0], heat)
        stops = color.color_ramp.elements
        stops[0].color, stops[1].color = EMBER, HOT
        stops.new(0.5).color = FLAME

        fire = self.tree.nodes.new("ShaderNodeEmission")
        self.plug(fire.inputs["Color"], color.outputs[0])
        self.plug(fire.inputs["Strength"], strength)
        both = self.tree.nodes.new("ShaderNodeAddShader")
        cold = self.output.inputs["Volume"].links[0].from_socket
        self.tree.links.new(cold, both.inputs[0])
        self.tree.links.new(fire.outputs[0], both.inputs[1])
        self.tree.links.new(both.outputs[0], self.output.inputs["Volume"])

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


def spikes(hit, color):
    """Dark earth in jets of every length, fastest and thickest near upright."""
    field = Field("Spikes", color)
    seed = hit.frame * 3.7
    old = age(hit.frame)
    reach = field.clock(f"(1 - exp(-{DRAG} * {old})) / {DRAG}")
    fallen = field.clock(
        f"{GRAVITY / DRAG} * ({old} - (1 - exp(-{DRAG} * {old})) / {DRAG})"
    )
    thin = field.clock(f"(0.2 / (0.05 + {old}))**1.3 * exp(-{old} / 1.1)")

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
    thorns = field.ramp(field.noise(aim, 4.5, 4, seed + 5), 0.42, 0.75)
    needles = field.ramp(field.noise(aim, 14, 2, seed + 9), 0.5, 0.8)
    longer = field.math("ADD", field.product(thorns, 38), field.product(needles, 26))
    longer = field.product(field.math("ADD", longer, 12), lobes)
    upright = field.ramp(field.height(aim), 0.1, 0.95, 0.35, 1)
    column = field.ramp(field.height(aim), 0.7, 1, 0, 14)
    fastest = field.math("ADD", longer, field.product(thorns, 9))
    fastest = field.math("ADD", fastest, field.math("ADD", column, 7))
    fastest = field.product(fastest, upright, hit.size**0.5)

    tip = field.ramp(field.math("SUBTRACT", fastest, speed), 0, 6)
    clods = field.ramp(field.noise(launch, 0.42, 6, seed), 0.4, 0.62)
    field.fill(field.product(tip, clods, thin, 9 * (2 - hit.fuel)))
    return field.material


def rolling(hit, color):
    """Pale dust that the shock lifts off the ground and pushes outward."""
    field = Field("Rolling dust", color)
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
    field.fill(field.product(ring, under, torn, thin))
    return field.material


def fireball(hit, color):
    """Burning fuel that swells, climbs, and cools from the outside in to soot.

    It is one ball whose surface is pushed out in billows. The billows are laid on
    the ball's own scale, so they grow with it.
    """
    field = Field("Fireball", color)
    seed = hit.frame * 2.9
    old = age(hit.frame)
    radius = field.clock(
        f"{hit.size * hit.fuel} * (4.6 * (1 - exp(-5 * {old})) + 1.1 * ({old})**0.7)"
    )
    middle = field.clock(
        f"{hit.size * hit.fuel} * (2.6 * (1 - exp(-5 * {old})) + 3.4 * ({old})**0.8)"
    )
    thin = field.clock(f"1.6 / (1 + ({old} / 0.5)**2)")
    frayed = field.clock(f"0.05 + 0.5 * min({old}, 1.2)")
    cooled = field.clock(f"-0.14 + 0.75 * {old} + 0.5 * ({old})**2")
    rent = field.clock(f"0.3 + 0.22 * min({old}, 1)")

    off = field.vector("SUBTRACT", field.place, field.lift(middle))
    ball = field.vector("SCALE", off)
    field.plug(ball.node.inputs["Scale"], field.math("DIVIDE", 1.0, radius))
    # The foot is drawn in, as air rushes under a climbing fire.
    drawn = field.ramp(field.height(ball), 0.2, -1.1, 1, 1.2)
    reach = field.product(field.vector("LENGTH", ball), drawn)

    bent = field.bend(ball, seed)
    lumps = field.noise(bent, 0.9, 2, seed)
    depth = field.math("SUBTRACT", 1.0, reach)
    billows = field.billows(bent, 2.1)
    curls = field.billows(bent, 5.2)
    beads = field.billows(bent, 12)
    depth = field.math("ADD", depth, field.product(billows, 0.34))
    depth = field.math("ADD", depth, field.product(curls, 0.17))
    depth = field.math("ADD", depth, field.product(beads, 0.07))
    # Uneven enough that no burst keeps the outline of a ball.
    depth = field.math("ADD", depth, field.product(lumps, 2.0))
    depth = field.math("SUBTRACT", depth, 1.32)

    body = field.ramp(depth, 0, frayed)
    # Holes open in the soot as it ages, and the thrown dirt shows through them.
    shred = field.math("SUBTRACT", field.noise(bent, 3.4, 5, seed), rent)
    torn = field.ramp(shred, -0.08, 0.14, 0.06, 1)
    density = field.product(body, torn, thin)
    field.fill(density)

    # Smoke this thick shows only its skin, so the skin itself carries the pattern:
    # hot veins between folds of soot, and dark creases between the billows.
    veins = field.ramp(field.noise(bent, 2.4, 6, seed + 3), 0.36, 0.64)
    folds = field.math("ADD", field.product(billows, 0.4), field.product(curls, 0.5))
    folds = field.math("ADD", folds, field.product(beads, 0.3))
    creased = field.math("SUBTRACT", folds, 0.05)
    heat = field.math("ADD", field.product(veins, creased, 0.95), depth)
    heat = field.ramp(field.math("SUBTRACT", heat, cooled), 0.15, 1)
    glow = field.product(field.math("POWER", heat, 2.0), density, 5)
    field.burn(heat, glow)
    return field.material


def fill(scene, hit, name, material, size, step, length):
    """Fill a box over the crater with a material, sampled every `step` metres.

    `size` is the box's width and its height.
    """
    wide, tall = size
    bpy.ops.mesh.primitive_cube_add(size=1)
    box = bpy.context.object
    box.name = name
    for vertex in box.data.vertices:
        x, y, z = vertex.co
        vertex.co = (x * wide, y * wide, (z + 0.5) * tall - 2)
    box.location = hit.place
    box.rotation_euler.z = hit.turn + radians(20)
    box.data.materials.append(material)
    use_light(scene, box, "fire")

    # Cycles takes a tenth of the box's shortest side as its step.
    material.cycles.volume_step_rate = step / (
        min(size) / 10 * scene.cycles.volume_step_rate
    )
    for frame, hidden in (
        (hit.frame - 1, True),
        (hit.frame, False),
        (hit.frame + length, True),
    ):
        box.hide_render = hidden
        box.keyframe_insert("hide_render", frame=frame)
    return box


def throw(scene, hit, earth, dust):
    """The fire, the spikes and the rolling dust of one strike."""
    size = hit.size
    around = (18 * size, 18 * size)
    fill(scene, hit, "Fireball", fireball(hit, SOOT), around, 0.28 * size, 96)
    # Smaller boxes would cut the longest spikes along a straight line.
    spread = (52 * size**0.5, 36 * size**0.5)
    fill(scene, hit, "Spikes", spikes(hit, earth), spread, 0.4, 60)
    low = (24 * size, 8 * size)
    fill(scene, hit, "Rolling dust", rolling(hit, dust), low, 0.4, 96)
