"""Dirt and dust thrown by a shell, computed for each point of air.

Thrown dirt flies free, so its place at any age follows from the speed it left
the crater with. The shader runs that backwards: it asks how fast dirt must have
left to be here now, and reads its density from a noise over those speeds. The
spikes grow, slow down and fall with no simulation, and all lead to one point.
"""

from math import radians

import bpy
from mathutils import Vector
from shot.flight import FPS
from shot.passes import use_light

# Air slows the dirt: the share of its speed lost in a second.
DRAG = 1.7
GRAVITY = 9.8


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
        output = self.tree.nodes.new("ShaderNodeOutputMaterial")
        self.tree.links.new(both.outputs[0], output.inputs["Volume"])
        self.place = self.tree.nodes.new("ShaderNodeTexCoord").outputs["Object"]

    def plug(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def fill(self, density):
        for part in self.parts:
            self.plug(part.inputs["Density"], density)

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

    risen = field.vector("ADD", field.place, field.lift(fallen))
    slowness = field.math("DIVIDE", 1.0, reach)
    launch = field.vector("SCALE", risen)
    field.plug(launch.node.inputs["Scale"], slowness)
    aim = field.vector("NORMALIZE", launch)
    speed = field.vector("LENGTH", launch)

    # Broad lobes carry thin spikes, so no two sides of a burst match.
    lobes = field.ramp(field.noise(aim, 1.9, 1, seed), 0.35, 0.7)
    thorns = field.ramp(field.noise(aim, 7.5, 2, seed + 5), 0.42, 0.72)
    upright = field.ramp(field.height(aim), 0.1, 0.95, 0.35, 1)
    fastest = field.math("ADD", field.product(lobes, 14), field.product(thorns, 26))
    fastest = field.product(field.math("ADD", fastest, 5), upright, hit.size**0.5)

    tip = field.ramp(field.math("SUBTRACT", fastest, speed), 0, 6)
    clods = field.ramp(field.noise(launch, 0.42, 6, seed), 0.4, 0.62)
    field.fill(field.product(tip, clods, thin, 9))
    return field.material


def rolling(hit, color):
    """Pale dust that the shock lifts off the ground and pushes outward."""
    field = Field("Rolling dust", color)
    seed = hit.frame * 1.3
    old = age(hit.frame)
    front = field.clock(f"{7 * hit.size} * (1 - exp(-2.2 * {old})) + 0.8 * {old}")
    top = field.clock(f"{1.5 * hit.size} * (1 - exp(-2.5 * {old})) + 0.9 * {old}")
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


def fill(scene, hit, name, material, size, step, length):
    """Fill a box over the crater with a material, sampled every `step` metres."""
    bpy.ops.mesh.primitive_cube_add(size=1)
    box = bpy.context.object
    box.name = name
    for vertex in box.data.vertices:
        vertex.co = Vector(
            (vertex.co.x * size, vertex.co.y * size, (vertex.co.z + 0.5) * size / 2 - 2)
        )
    box.location = hit.place
    box.rotation_euler.z = hit.turn + radians(20)
    box.data.materials.append(material)
    use_light(scene, box, "fire")

    # Cycles takes a tenth of the box's shortest side as its step.
    material.cycles.volume_step_rate = step / (
        size / 20 * scene.cycles.volume_step_rate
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
    """The spikes and the rolling dust of one strike."""
    fill(scene, hit, "Spikes", spikes(hit, earth), 42 * hit.size**0.5, 0.4, 60)
    fill(scene, hit, "Rolling dust", rolling(hit, dust), 20 * hit.size, 0.4, 96)
