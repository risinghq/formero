"""The exhaust behind an engine: flame, shock diamonds, and the haze of hot air.

Each part is a hollow skin that adds light where it is seen face on. That is how
thin glowing gas looks, and it leaves none of the noise a volume would.
"""

import math

import bpy
from shot.rig import drive

SEGMENTS = 48

# Rows of (metres behind the nozzle, radius) at full thrust. The flame starts
# inside, at the flame holder. Up to the lip it must stay narrower than the open
# petals of craft.py, or it shines through them and the metal looks like glass.
FLAME = [
    (-0.6, 0.34),
    (0, 0.36),
    (0.4, 0.39),
    (1.1, 0.35),
    (2.0, 0.26),
    (3.2, 0.14),
    (4.4, 0.02),
]
CORE = [(-0.6, 0.3), (0, 0.32), (0.5, 0.28), (1.2, 0.19), (2.1, 0.09), (2.9, 0.01)]
HAZE = [(0, 0.45), (1.5, 0.6), (4, 0.95), (7, 1.3), (10, 1.6)]
KNOTS = 5


def diamonds():
    """The bright knots where the jet squeezes and spreads, each one smaller."""
    rows = []
    at = 0.2
    for index in range(KNOTS):
        size = 0.82**index
        for step in range(9):
            swell = math.sin(math.pi * step / 8) ** 1.5
            rows.append((at + 0.62 * size * step / 8, 0.13 * size * (0.25 + swell)))
        at += 0.62 * size
    return rows


def lathe(name, rows, material):
    """Spin a profile about +Y, the way the exhaust leaves."""
    turns = [math.tau * step / SEGMENTS for step in range(SEGMENTS)]
    points = [
        (radius * math.cos(turn), along, radius * math.sin(turn))
        for along, radius in rows
        for turn in turns
    ]
    faces = []
    for ring in range(0, len(points) - SEGMENTS, SEGMENTS):
        for step in range(SEGMENTS):
            here, after = ring + step, ring + (step + 1) % SEGMENTS
            faces.append((here, here + SEGMENTS, after + SEGMENTS, after))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.materials.append(material)
    mesh.shade_smooth()
    skin = bpy.data.objects.new(name, mesh)
    skin.visible_shadow = skin.visible_diffuse = skin.visible_volume_scatter = False
    bpy.context.scene.collection.objects.link(skin)
    return skin


class Gas:
    """A material that only adds light, with short names for its nodes."""

    def __init__(self, name):
        self.material = bpy.data.materials.new(name)
        self.material.cycles.emission_sampling = "NONE"
        self.tree = self.material.node_tree
        self.tree.nodes.clear()
        self.place = self.tree.nodes.new("ShaderNodeTexCoord").outputs["Object"]

    def math(self, operation, first, second=0.0):
        node = self.tree.nodes.new("ShaderNodeMath")
        node.operation = operation
        for socket, value in zip(node.inputs, (first, second), strict=False):
            if isinstance(value, bpy.types.NodeSocket):
                self.tree.links.new(value, socket)
            else:
                socket.default_value = value
        return node.outputs[0]

    def facing(self, power):
        """One where the skin faces the eye, zero at its rim."""
        rim = self.tree.nodes.new("ShaderNodeLayerWeight")
        rim.inputs["Blend"].default_value = 0.5
        return self.math(
            "POWER", self.math("SUBTRACT", 1.0, rim.outputs["Facing"]), power
        )

    def along(self, length, power):
        """Bright from the nozzle on, then falling to zero at the tail."""
        split = self.tree.nodes.new("ShaderNodeSeparateXYZ")
        self.tree.links.new(self.place, split.inputs[0])
        gone = self.math("DIVIDE", split.outputs["Y"], length)
        left = self.math("MAXIMUM", self.math("SUBTRACT", 1.0, gone), 0.0)
        lit = self.math("ADD", self.math("MULTIPLY", split.outputs["Y"], 0.7), 0.65)
        lit = self.math("MINIMUM", lit, 1.0)
        return self.math("MULTIPLY", self.math("POWER", left, power), lit)

    def streaks(self, low):
        """Turbulence drawn out along the jet, from `low` to one."""
        mapping = self.tree.nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (4, 0.45, 4)
        self.tree.links.new(self.place, mapping.inputs["Vector"])
        noise = self.tree.nodes.new("ShaderNodeTexNoise")
        noise.name = "Streaks"
        noise.noise_dimensions = "4D"
        noise.inputs["Detail"].default_value = 3
        self.tree.links.new(mapping.outputs[0], noise.inputs["Vector"])

        ramp = self.tree.nodes.new("ShaderNodeMapRange")
        ramp.inputs["From Min"].default_value = 0.35
        ramp.inputs["From Max"].default_value = 0.65
        ramp.inputs["To Min"].default_value = low
        self.tree.links.new(noise.outputs[0], ramp.inputs["Value"])
        return ramp.outputs[0]

    def shine(self, color, *factors):
        """Glow with the product of the factors. `Power` waits for the throttle."""
        power = self.tree.nodes.new("ShaderNodeValue")
        power.name = "Power"
        strength = power.outputs[0]
        for factor in factors:
            strength = self.math("MULTIPLY", strength, factor)

        light = self.tree.nodes.new("ShaderNodeEmission")
        light.inputs["Color"].default_value = color
        self.tree.links.new(strength, light.inputs["Strength"])
        clear = self.tree.nodes.new("ShaderNodeBsdfTransparent")
        both = self.tree.nodes.new("ShaderNodeAddShader")
        self.tree.links.new(light.outputs[0], both.inputs[0])
        self.tree.links.new(clear.outputs[0], both.inputs[1])
        output = self.tree.nodes.new("ShaderNodeOutputMaterial")
        self.tree.links.new(both.outputs[0], output.inputs["Surface"])
        return self.material


def skins(side):
    """The parts of one jet: name, profile, material, and brightness by thrust.

    Dry thrust is only hot air. The flame grows as the burner lights, and the
    diamonds stand out last.
    """
    flame = Gas(f"Flame{side}")
    flame.shine(
        (1, 0.3, 0.035, 1),
        flame.facing(2.6),
        flame.along(4.4, 1.6),
        flame.streaks(0.5),
    )
    core = Gas(f"Core{side}")
    core.shine(
        (1, 0.55, 0.13, 1), core.facing(2.4), core.along(2.9, 1.3), core.streaks(0.7)
    )
    knots = Gas(f"Diamonds{side}")
    knots.shine((1, 0.76, 0.36, 1), knots.facing(3.2), knots.along(3.0, 1.4))
    haze = Gas(f"Haze{side}")
    haze.shine((1, 1, 1, 1), haze.facing(1.0), haze.along(10, 1.0))
    return (
        ("Flame", FLAME, flame.material, "1.8 * thrust**2.5"),
        ("Core", CORE, core.material, "3 * thrust**3"),
        ("Diamonds", diamonds(), knots.material, "7 * thrust**5"),
        ("Haze", HAZE, haze.material, "0.2 + 0.4 * thrust"),
    )


def lamp(side):
    """The light the flame throws on the tail, the dust and the ground."""
    light = bpy.data.lights.new(f"Jet light{side}", "POINT")
    light.color = (1, 0.42, 0.14)
    light.shadow_soft_size = 0.4
    item = bpy.data.objects.new(f"Jet light{side}", light)
    # Closer in, it would light the petals evenly from outside.
    item.location = (0, 2, 0)
    item.visible_camera = False
    bpy.context.scene.collection.objects.link(item)
    return item


def exhaust(pivot, side, level):
    """Hang a jet from its nozzle joint.

    `level` is an expression of the rig's controls, 0 to 1. The function that
    comes back connects the jet to it, once the rig has its controls.
    """
    jet = []
    for name, rows, material, power in skins(side):
        skin = lathe(f"{name}{side}", rows, material)
        skin.parent = pivot
        jet.append((skin, power))
    light = lamp(side)
    light.parent = pivot

    def ignite(armature):
        for skin, power in jet:
            tree = skin.data.materials[0].node_tree
            bright = 'nodes["Power"].outputs[0].default_value'
            drive(tree, bright, -1, armature, power.replace("thrust", f"({level})"))
            if "Streaks" in tree.nodes:
                seed = 'nodes["Streaks"].inputs["W"].default_value'
                drive(tree, seed, -1, armature, "frame * 0.9")
            drive(skin, "scale", 1, armature, f"0.25 + 0.75 * ({level})")
        drive(light.data, "energy", -1, armature, f"3000 * ({level})**2")

    return ignite
