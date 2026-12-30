"""Worn materials for the aircraft. Wear follows edges, recesses and airflow."""

import bpy
from shot.world import DUST, blend


class Paint:
    """Give short names to the shader nodes a worn surface needs."""

    def __init__(self, name):
        self.material = bpy.data.materials.new(name)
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

    def bump(self, height, distance, radius):
        node = self.tree.nodes.new("ShaderNodeBump")
        node.inputs["Distance"].default_value = distance
        node.inputs["Strength"].default_value = 0.5
        self.tree.links.new(height, node.inputs["Height"])
        self.tree.links.new(self.rounded(radius), node.inputs["Normal"])
        self.set("Normal", node.outputs[0])


def enamel(name, color, wear=1.0):
    """Sprayed armour: chipped edges, soot in the gaps, streaks down the flow."""
    paint = Paint(name)
    shade = tuple(channel * 0.62 for channel in color[:3]) + (1,)
    base = blend(paint.tree, paint.tone(), shade, color)
    faded = paint.ramp(paint.noise(1.1), 0.35, 0.7)
    base = blend(paint.tree, paint.math("MULTIPLY", faded, 0.3), base, DUST)

    streaks = paint.ramp(paint.noise(9, 4, (1, 0.07, 1)), 0.52, 0.74)
    soot = paint.math("MULTIPLY", streaks, 0.75 * wear)
    soot = paint.math("ADD", soot, paint.math("MULTIPLY", paint.recesses(0.12), 0.8))
    base = blend(paint.tree, soot, base, (0.035, 0.026, 0.02, 1))

    flakes = paint.ramp(paint.noise(26, 8), 0.5, 0.56)
    chips = paint.math("MULTIPLY", paint.edges(0.014), flakes)
    scars = paint.ramp(paint.noise(5.5, 12), 0.665, 0.68)
    bare = paint.math("ADD", chips, paint.math("MULTIPLY", scars, 0.8 * wear))
    paint.set("Base Color", blend(paint.tree, bare, base, (0.2, 0.185, 0.17, 1)))
    paint.set("Metallic", bare)
    paint.set("Roughness", paint.ramp(paint.noise(7, 8), 0.3, 0.7, 0.34, 0.62))
    paint.bump(paint.noise(55, 6), 0.0012, 0.006)
    return paint.material


def metal(name, color, rough):
    paint = Paint(name)
    dark = tuple(channel * 0.5 for channel in color[:3]) + (1,)
    base = blend(paint.tree, paint.tone(), dark, color)
    grime = paint.math("MULTIPLY", paint.recesses(0.1), 0.85)
    paint.set("Base Color", blend(paint.tree, grime, base, (0.02, 0.016, 0.013, 1)))
    paint.set("Metallic", 0.9)
    paint.set("Roughness", paint.ramp(paint.noise(12, 8), 0.3, 0.7, rough, rough + 0.3))
    paint.bump(paint.noise(40, 6), 0.001, 0.005)
    return paint.material


def glass():
    paint = Paint("Canopy glass")
    paint.set("Base Color", (0.5, 0.42, 0.3, 1))
    paint.set("Transmission Weight", 1.0)
    paint.set("Roughness", paint.ramp(paint.noise(4, 9), 0.4, 0.75, 0.01, 0.12))
    paint.set("IOR", 1.3)
    paint.set("Coat Weight", 1.0)
    return paint.material


def glow(name, color, strength):
    paint = Paint(name)
    paint.set("Base Color", (0, 0, 0, 1))
    paint.set("Emission Color", color)
    paint.set("Emission Strength", strength)
    return paint.material


def cloth(name, color):
    paint = Paint(name)
    paint.set("Base Color", color)
    paint.set("Roughness", 0.75)
    paint.bump(paint.noise(300, 2), 0.001, 0.004)
    return paint.material


def aircraft():
    return {
        "armour": enamel("Sand armour", (0.47, 0.36, 0.25, 1)),
        "accent": enamel("Red markings", (0.42, 0.055, 0.03, 1), 1.3),
        "slate": enamel("Slate armour", (0.1, 0.105, 0.115, 1), 0.7),
        "stencil": enamel("Stencil", (0.05, 0.045, 0.04, 1), 0.5),
        "structure": metal("Structure", (0.07, 0.07, 0.075, 1), 0.42),
        "steel": metal("Steel", (0.4, 0.38, 0.35, 1), 0.26),
        "heated": metal("Heated steel", (0.3, 0.2, 0.14, 1), 0.3),
        "glass": glass(),
        "visor": metal("Visor", (0.06, 0.035, 0.015, 1), 0.06),
        "burn": glow("Engine burn", (1, 0.42, 0.14, 1), 28),
        "lamp": glow("Lamp", (0.55, 0.9, 1, 1), 7),
        "suit": cloth("Flight suit", (0.12, 0.09, 0.06, 1)),
        "helmet": enamel("Helmet", (0.5, 0.48, 0.44, 1), 0.6),
    }
