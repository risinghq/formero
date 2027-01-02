"""Worn materials for the aircraft. Wear follows edges, recesses and airflow."""

import bpy
from shot.world import DUST, blend


class Paint:
    """Give short names to the shader nodes a worn surface needs.

    The plain colour, roughness and metalness show in Blender's viewport and
    stand in for the painted wear in a GLB.
    """

    def __init__(self, name, color, rough=0.5, metallic=0.0):
        self.material = bpy.data.materials.new(name)
        self.material.diffuse_color = color
        self.material.roughness = rough
        self.material.metallic = metallic
        self.tree = self.material.node_tree
        self.shader = self.tree.nodes["Principled BSDF"]
        coords = self.tree.nodes.new("ShaderNodeTexCoord")
        self.place = coords.outputs["Object"]

    def set(self, name, value):
        socket = self.shader.inputs[name]
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def noise(self, scale, detail=5.0, stretch=(1, 1, 1)):
        mapping = self.tree.nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = stretch
        self.tree.links.new(self.place, mapping.inputs["Vector"])
        node = self.tree.nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        self.tree.links.new(mapping.outputs[0], node.inputs["Vector"])
        return node.outputs[0]

    def math(self, operation, first, second=0.0):
        node = self.tree.nodes.new("ShaderNodeMath")
        node.operation = operation
        node.use_clamp = operation in ("MULTIPLY", "ADD", "SUBTRACT")
        for socket, value in zip(node.inputs, (first, second), strict=False):
            if isinstance(value, bpy.types.NodeSocket):
                self.tree.links.new(value, socket)
            else:
                socket.default_value = value
        return node.outputs[0]

    def ramp(self, value, start, end, low=0.0, high=1.0):
        node = self.tree.nodes.new("ShaderNodeMapRange")
        node.interpolation_type = "SMOOTHSTEP"
        for name, number in (
            ("From Min", start),
            ("From Max", end),
            ("To Min", low),
            ("To Max", high),
        ):
            node.inputs[name].default_value = number
        self.tree.links.new(value, node.inputs["Value"])
        return node.outputs[0]

    def tone(self):
        node = self.tree.nodes.new("ShaderNodeAttribute")
        node.attribute_name = "tone"
        return node.outputs["Fac"]

    def rounded(self, radius):
        """The normal as if every hard edge had this radius."""
        node = self.tree.nodes.new("ShaderNodeBevel")
        node.samples = 6
        node.inputs["Radius"].default_value = radius
        return node.outputs[0]

    def edges(self, radius):
        """One on a worn edge, zero on a flat face."""
        true = self.tree.nodes.new("ShaderNodeNewGeometry").outputs["Normal"]
        dot = self.tree.nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        self.tree.links.new(self.rounded(radius), dot.inputs[0])
        self.tree.links.new(true, dot.inputs[1])
        return self.ramp(dot.outputs["Value"], 0.985, 0.86)

    def recesses(self, distance):
        """One deep in a gap, zero in the open."""
        node = self.tree.nodes.new("ShaderNodeAmbientOcclusion")
        node.samples = 6
        node.inputs["Distance"].default_value = distance
        return self.ramp(node.outputs["AO"], 0.85, 0.3)

    def facing(self, axis, start, end):
        """One where the surface faces along an axis of its own part."""
        coords = self.tree.nodes.new("ShaderNodeTexCoord")
        split = self.tree.nodes.new("ShaderNodeSeparateXYZ")
        self.tree.links.new(coords.outputs["Normal"], split.inputs[0])
        return self.ramp(split.outputs[axis], start, end)

    def squares(self, scale):
        """One inside a few scattered boxes, as masked-off touch-up paint."""
        node = self.tree.nodes.new("ShaderNodeTexVoronoi")
        node.distance = "CHEBYCHEV"
        node.inputs["Scale"].default_value = scale
        self.tree.links.new(self.place, node.inputs["Vector"])
        split = self.tree.nodes.new("ShaderNodeSeparateColor")
        self.tree.links.new(node.outputs["Color"], split.inputs[0])
        chosen = self.ramp(split.outputs[0], 0.74, 0.75)
        return self.math("MULTIPLY", chosen, self.ramp(node.outputs[0], 0.3, 0.29))

    def raised(self, height, distance, normal):
        node = self.tree.nodes.new("ShaderNodeBump")
        node.inputs["Distance"].default_value = distance
        node.inputs["Strength"].default_value = 0.5
        self.tree.links.new(height, node.inputs["Height"])
        self.tree.links.new(normal, node.inputs["Normal"])
        return node.outputs[0]

    def bump(self, height, distance, radius, warble=0.0):
        """Fine relief. `warble` bends flat sheet by so many metres, because no
        real panel gives a straight reflection."""
        normal = self.rounded(radius)
        if warble:
            normal = self.raised(self.noise(2.1, 1), warble, normal)
        self.set("Normal", self.raised(height, distance, normal))


def enamel(name, color, wear=1.0):
    """Sprayed armour after years of service.

    From the first coat out: panels swapped from other aircraft, sun fade,
    squares of touch-up paint, grime along the seams, stains that run aft, soot
    under the belly, sand-blasted leading edges and chips to bare metal.
    """
    paint = Paint(name, color)
    shade = tuple(channel * 0.66 for channel in color[:3]) + (1,)
    base = blend(paint.tree, paint.tone(), shade, color)
    faded = paint.ramp(paint.noise(1.1), 0.35, 0.7)
    base = blend(paint.tree, paint.math("MULTIPLY", faded, 0.4), base, DUST)
    fresh = tuple(channel * 0.75 for channel in color[:3]) + (1,)
    rubbed = paint.ramp(paint.noise(8, 7), 0.4, 0.6, 0.05, 0.32)
    touched = paint.math("MULTIPLY", paint.squares(2.3), rubbed)
    base = blend(paint.tree, touched, base, fresh)

    grimy = paint.ramp(paint.noise(3.5, 6), 0.35, 0.65, 0.1, 1.0)
    seams = paint.math("MULTIPLY", paint.recesses(0.045), grimy)
    streaks = paint.ramp(paint.noise(9, 4, (1, 0.07, 1)), 0.5, 0.7)
    leaks = paint.ramp(paint.noise(22, 2, (1, 0.03, 1)), 0.62, 0.7)
    # Leaks start and stop, so no two run for the same length.
    broken = paint.ramp(paint.noise(2.7), 0.45, 0.6)
    leaks = paint.math("MULTIPLY", leaks, broken)
    belly = paint.math("MULTIPLY", paint.facing("Z", -0.2, -0.9), 0.4)
    soot = paint.math("MULTIPLY", streaks, 0.5 * wear)
    for layer in (
        paint.math("MULTIPLY", leaks, 0.7 * wear),
        paint.math("MULTIPLY", seams, 0.55),
        paint.math("MULTIPLY", belly, grimy),
    ):
        soot = paint.math("ADD", soot, layer)
    soot = paint.math("MULTIPLY", soot, 0.85)
    base = blend(paint.tree, soot, base, (0.035, 0.026, 0.02, 1))

    ragged = paint.ramp(paint.noise(14, 9), 0.42, 0.6)
    blasted = paint.math("MULTIPLY", paint.facing("Y", -0.6, -0.95), ragged)
    primer = paint.math("MULTIPLY", blasted, 0.8 * wear)
    base = blend(paint.tree, primer, base, (0.3, 0.27, 0.22, 1))

    flakes = paint.ramp(paint.noise(26, 8), 0.44, 0.52)
    chips = paint.math("MULTIPLY", paint.edges(0.022), flakes)
    scars = paint.ramp(paint.noise(5.5, 12), 0.65, 0.665)
    bare = paint.math("ADD", chips, paint.math("MULTIPLY", scars, 0.8 * wear))
    paint.set("Base Color", blend(paint.tree, bare, base, (0.2, 0.185, 0.17, 1)))
    paint.set("Metallic", bare)
    paint.set("Roughness", paint.ramp(paint.noise(7, 8), 0.3, 0.7, 0.38, 0.78))
    paint.bump(paint.noise(55, 6), 0.0012, 0.006, warble=0.014)
    return paint.material


def metal(name, color, rough, size=1.0):
    """Bare metal with grime in the gaps. `size` shrinks the wear with the part."""
    paint = Paint(name, color, rough + 0.15, 0.9)
    dark = tuple(channel * 0.5 for channel in color[:3]) + (1,)
    base = blend(paint.tree, paint.tone(), dark, color)
    grime = paint.math("MULTIPLY", paint.recesses(0.1 * size), 0.85)
    paint.set("Base Color", blend(paint.tree, grime, base, (0.02, 0.016, 0.013, 1)))
    paint.set("Metallic", 0.9)
    smudge = paint.noise(12 / size, 8)
    paint.set("Roughness", paint.ramp(smudge, 0.3, 0.7, rough, rough + 0.3))
    paint.bump(paint.noise(40 / size, 6), 0.001 * size, 0.005 * size)
    return paint.material


def glass():
    tint = (0.5, 0.42, 0.3, 1)
    paint = Paint("Canopy glass", tint, 0.05)
    paint.set("Base Color", tint)
    paint.set("Transmission Weight", 1.0)
    paint.set("Roughness", paint.ramp(paint.noise(4, 9), 0.4, 0.75, 0.01, 0.12))
    paint.set("IOR", 1.3)
    paint.set("Coat Weight", 1.0)
    # Styles that draw glass as a solid colour read this one.
    paint.material.diffuse_color = (0.07, 0.15, 0.2, 1)
    return paint.material


def glow(name, color, strength):
    paint = Paint(name, (0, 0, 0, 1))
    paint.set("Base Color", (0, 0, 0, 1))
    paint.set("Emission Color", color)
    paint.set("Emission Strength", strength)
    return paint.material


def furnace(name, color, strength):
    """The fire seen down a nozzle: hot in the middle, behind its flame holder."""
    paint = Paint(name, (0, 0, 0, 1))
    split = paint.tree.nodes.new("ShaderNodeSeparateXYZ")
    paint.tree.links.new(paint.place, split.inputs[0])
    across, up = split.outputs["X"], split.outputs["Z"]
    square = paint.math(
        "ADD", paint.math("MULTIPLY", across, across), paint.math("MULTIPLY", up, up)
    )
    radius = paint.math("SQRT", square)

    heat = paint.ramp(radius, 0.1, 0.9, 1.0, 0.1)
    off_ring = paint.math("ABSOLUTE", paint.math("ADD", radius, -0.5))
    heat = paint.math("MULTIPLY", heat, paint.ramp(off_ring, 0.03, 0.09, 0.3, 1.0))

    paint.set("Base Color", (0, 0, 0, 1))
    paint.set("Emission Color", color)
    paint.set("Emission Strength", paint.ramp(heat, 0, 1, 0, strength))
    return paint.material


def cloth(name, color, size=1.0):
    paint = Paint(name, color, 0.75)
    paint.set("Base Color", color)
    paint.set("Roughness", 0.75)
    paint.bump(paint.noise(300 / size, 2), 0.001 * size, 0.004 * size)
    return paint.material


def attribute(paint, name, output="Fac"):
    node = paint.tree.nodes.new("ShaderNodeAttribute")
    node.attribute_name = name
    return node.outputs[output]


def fabric(name, color):
    """Paint that follows a skinned surface instead of sliding across it."""
    paint = Paint(name, color, 0.85)
    paint.place = attribute(paint, "rest", "Vector")
    paint.set("Sheen Weight", 0.25)
    paint.set("Sheen Roughness", 0.5)
    return paint


def glove():
    """Woven flame cloth on the back, worn leather on the palm, a sewn seam."""
    paint = fabric("Glove", (0.085, 0.085, 0.058, 1))
    facing = attribute(paint, "facing")
    leather = paint.ramp(facing, 0.06, 0.1)

    dirt = paint.ramp(paint.noise(110, 12), 0.38, 0.8)
    cloth = blend(paint.tree, dirt, (0.085, 0.09, 0.062, 1), (0.05, 0.047, 0.034, 1))
    hide = blend(paint.tree, dirt, (0.2, 0.135, 0.08, 1), (0.11, 0.07, 0.04, 1))
    base = blend(paint.tree, leather, cloth, hide)
    strap = attribute(paint, "strap")
    base = blend(paint.tree, strap, base, (0.035, 0.036, 0.03, 1))
    stitches = paint.ramp(paint.noise(700, 0), 0.42, 0.52)
    thread = paint.math("MULTIPLY", attribute(paint, "seam"), stitches)
    paint.set("Base Color", blend(paint.tree, thread, base, (0.24, 0.2, 0.14, 1)))

    paint.set("Roughness", paint.ramp(leather, 0, 1, 0.9, 0.5))
    weave = paint.math("MULTIPLY", paint.noise(1900, 1), 0.6)
    grain = paint.math("MULTIPLY", paint.noise(420, 6), 0.4)
    paint.bump(paint.math("ADD", weave, grain), 0.0006, 0.0004)
    return paint.material


def sleeve():
    paint = fabric("Sleeve", (0.115, 0.11, 0.068, 1))
    dirt = paint.ramp(paint.noise(18, 9), 0.45, 0.75)
    base = blend(paint.tree, dirt, (0.12, 0.115, 0.072, 1), (0.07, 0.058, 0.038, 1))
    paint.set("Base Color", base)
    paint.set("Roughness", 0.88)
    paint.bump(paint.noise(1500, 2), 0.0008, 0.0005)
    return paint.material


def controls():
    """Finishes for parts the size of a hand."""
    return {
        "rubber": cloth("Grip rubber", (0.025, 0.025, 0.026, 1), 0.2),
        "steel": metal("Control steel", (0.4, 0.38, 0.35, 1), 0.26, 0.12),
        "accent": cloth("Control red", (0.42, 0.04, 0.02, 1), 0.1),
    }


def aircraft():
    return {
        "armour": enamel("Sand armour", (0.47, 0.36, 0.25, 1)),
        "accent": enamel("Red markings", (0.42, 0.055, 0.03, 1), 1.3),
        "slate": enamel("Slate armour", (0.1, 0.105, 0.115, 1), 0.7),
        "stencil": enamel("Stencil", (0.05, 0.045, 0.04, 1), 0.5),
        "structure": metal("Structure", (0.07, 0.07, 0.075, 1), 0.42),
        "steel": metal("Steel", (0.4, 0.38, 0.35, 1), 0.26),
        "heated": metal("Heated steel", (0.3, 0.2, 0.14, 1), 0.3),
        "charred": metal("Charred lining", (0.05, 0.042, 0.037, 1), 0.6),
        "chrome": metal("Chrome", (0.75, 0.75, 0.77, 1), 0.07),
        "rubber": cloth("Rubber", (0.022, 0.021, 0.02, 1)),
        "glass": glass(),
        "visor": metal("Visor", (0.06, 0.035, 0.015, 1), 0.06),
        "burn": furnace("Engine burn", (1, 0.36, 0.1, 1), 12),
        "lamp": glow("Lamp", (0.55, 0.9, 1, 1), 1),
        "port": glow("Port lamp", (1, 0.07, 0.03, 1), 0.7),
        "starboard": glow("Starboard lamp", (0.05, 0.8, 0.5, 1), 0.45),
        "suit": cloth("Flight suit", (0.12, 0.09, 0.06, 1)),
        "helmet": enamel("Helmet", (0.5, 0.48, 0.44, 1), 0.6),
    }
