"""Finish a multilayer EXR with a stack of compositor layers.

Every layer is one node group with an image in and an image out. Mute the node
in Blender (M) to see the frame without that layer.
"""

from dataclasses import dataclass, field

import bpy
from shot.passes import LIGHTS

BLACK = (0, 0, 0, 1)
LUMINANCE = (0.2126, 0.7152, 0.0722)


@dataclass
class Look:
    """The creative settings of one shot. Exposures are in stops."""

    exposure: dict = field(default_factory=dict)
    fog: float = 0.14
    fog_color: tuple = (0.86, 0.66, 0.5, 1)
    sun_at: tuple = (0.8, 0.85)
    flare: float = 0.25
    subject: str = ""
    grain: float = 0.035
    vignette: float = 0.3


class Layer:
    """Build one node group and give short names to the nodes it uses."""

    def __init__(self, name, extra=()):
        self.tree = bpy.data.node_groups.new(name, "CompositorNodeTree")
        interface = self.tree.interface
        interface.new_socket("Image", in_out="INPUT", socket_type="NodeSocketColor")
        for label in extra:
            interface.new_socket(label, in_out="INPUT", socket_type="NodeSocketFloat")
        interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")

        self.source = self.tree.nodes.new("NodeGroupInput")
        self.sink = self.tree.nodes.new("NodeGroupOutput")
        self.image = self.source.outputs["Image"]

    def node(self, kind, inputs=None, **settings):
        node = self.tree.nodes.new(kind)
        for name, value in settings.items():
            setattr(node, name, value)
        for name, value in (inputs or {}).items():
            self.plug(node.inputs[name], value)
        return node

    def plug(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def mix(self, blend, first, second, factor=1.0):
        node = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        node.clamp_factor = True
        sockets = [socket for socket in node.inputs if socket.enabled]
        for socket, value in zip(sockets, (factor, first, second)):
            self.plug(socket, value)
        return next(socket for socket in node.outputs if socket.enabled)

    def math(self, operation, first, second=0.0, clamp=False):
        node = self.node("ShaderNodeMath", operation=operation, use_clamp=clamp)
        self.plug(node.inputs[0], first)
        self.plug(node.inputs[1], second)
        return node.outputs[0]

    def ramp(self, value, start, end):
        node = self.node(
            "ShaderNodeMapRange",
            {"Value": value, "From Min": start, "From Max": end},
            interpolation_type="SMOOTHSTEP",
        )
        return node.outputs[0]

    def blur(self, image, pixels):
        node = self.node(
            "CompositorNodeBlur",
            {"Image": image, "Size": (pixels, pixels), "Type": "Fast Gaussian"},
        )
        return node.outputs[0]

    def luminance(self, image):
        split = self.node("CompositorNodeSeparateColor", {"Image": image})
        channels = [
            self.math("MULTIPLY", socket, weight)
            for socket, weight in zip(split.outputs, LUMINANCE)
        ]
        return self.math("ADD", self.math("ADD", *channels[:2]), channels[2])

    def finish(self, image):
        self.tree.links.new(image, self.sink.inputs[0])
        return self.tree


def local_levels(look, scale):
    """Deepen contrast between areas a few percent of the frame wide."""
    layer = Layer("Local levels")
    light = layer.math("ADD", layer.luminance(layer.image), 0.02)
    around = layer.blur(light, 60 * scale)
    gain = layer.math("POWER", layer.math("DIVIDE", light, around), 0.22)
    return layer.finish(layer.mix("MULTIPLY", layer.image, gain))


def depth_levels(look, scale):
    """Darken the foreground so the eye moves into the frame."""
    layer = Layer("Depth levels", ["Mist"])
    near = layer.math(
        "SUBTRACT", 1.0, layer.ramp(layer.source.outputs["Mist"], 0, 0.03)
    )
    return layer.finish(layer.mix("MULTIPLY", layer.image, (0.62, 0.6, 0.62, 1), near))


def subject_exposure(look, scale):
    """Lift the subject alone, inside its own matte."""
    layer = Layer("Local exposure", ["Matte"])
    brighter = layer.node(
        "CompositorNodeExposure", {"Image": layer.image, "Exposure": 0.35}
    )
    return layer.finish(
        layer.mix(
            "MIX", layer.image, brighter.outputs[0], layer.source.outputs["Matte"]
        )
    )


def density(look, scale):
    """Print the shadows down and cool them slightly."""
    layer = Layer("Density and shadows")
    shade = layer.math(
        "SUBTRACT", 1.0, layer.ramp(layer.luminance(layer.image), 0, 0.16)
    )
    return layer.finish(
        layer.mix("MULTIPLY", layer.image, (0.66, 0.68, 0.76, 1), shade)
    )


def fog(look, scale):
    """Add air by distance, broken up so it does not read as a flat veil."""
    layer = Layer("Atmospheric fog", ["Mist"])
    mist = layer.math("POWER", layer.source.outputs["Mist"], 0.7)
    amount = layer.math("MULTIPLY", mist, look.fog, clamp=True)
    return layer.finish(layer.mix("MIX", layer.image, look.fog_color, amount))


def sun_flare(look, scale):
    """Spill the sun across the lens as soft beams. Lamps and glints cast none."""
    layer = Layer("Sun flare", ["Mist"])
    sky = layer.ramp(layer.source.outputs["Mist"], 0.97, 1)
    beams = layer.node(
        "CompositorNodeGlare",
        {
            "Image": layer.mix("MIX", (0, 0, 0, 1), layer.image, sky),
            "Type": "Sun Beams",
            "Threshold": 1.6,
            "Sun Position": look.sun_at,
            "Size": 0.45,
        },
    )
    return layer.finish(
        layer.mix("ADD", layer.image, beams.outputs["Glare"], look.flare)
    )


def lens_flare(look, scale):
    """Reflect the brightest points between the lens elements."""
    layer = Layer("Lens flare")
    ghosts = layer.node(
        "CompositorNodeGlare",
        {
            "Image": layer.image,
            "Type": "Ghosts",
            "Threshold": 4.0,
            "Iterations": 3,
            "Color Modulation": 0.3,
        },
    )
    return layer.finish(
        layer.mix("ADD", layer.image, ghosts.outputs["Glare"], look.flare * 0.3)
    )


def highlights(look, scale):
    """Bloom the highlights the way a coated lens does."""
    layer = Layer("Highlights")
    glow = layer.node(
        "CompositorNodeGlare",
        {
            "Image": layer.image,
            "Type": "Bloom",
            "Threshold": 1.1,
            "Smoothness": 0.5,
            "Size": 0.6,
        },
    )
    return layer.finish(layer.mix("ADD", layer.image, glow.outputs["Glare"], 0.12))


def halation(look, scale):
    """Bleed red around highlights, as light does through a film base."""
    layer = Layer("Halation")
    bright = layer.ramp(layer.luminance(layer.image), 0.8, 3.0)
    spread = layer.blur(bright, 9 * scale)
    return layer.finish(
        layer.mix(
            "ADD",
            layer.image,
            (0.5, 0.11, 0.03, 1),
            layer.math("MULTIPLY", spread, 0.3),
        )
    )


def lens(look, scale):
    """Bend the edges a little and separate their colours."""
    layer = Layer("Lens distortion and fringing")
    bent = layer.node(
        "CompositorNodeLensdist",
        {"Image": layer.image, "Distortion": 0.012, "Dispersion": 0.006, "Fit": True},
    )
    soft = layer.blur(bent.outputs[0], 0.6 * scale)
    return layer.finish(soft)


def vignette(look, scale):
    """Let the corners fall off with the square of their distance."""
    layer = Layer("Vignette")
    place = layer.node("CompositorNodeImageCoordinates", {"Image": layer.image})
    offset = layer.node(
        "ShaderNodeVectorMath", {0: place.outputs["Normalized"]}, operation="LENGTH"
    )
    edge = layer.math("POWER", offset.outputs["Value"], 2.0)
    amount = layer.math("MULTIPLY", edge, look.vignette, clamp=True)
    return layer.finish(layer.mix("MULTIPLY", layer.image, BLACK, amount))


def contrast(look, scale):
    """Pivot contrast around middle grey in linear light."""
    layer = Layer("Contrast")
    graded = layer.node("CompositorNodeColorBalance", {"Image": layer.image})
    graded.inputs["Type"].default_value = "Offset/Power/Slope (ASC-CDL)"
    named = {socket.identifier: socket for socket in graded.inputs}
    named["Base Power"].default_value = 1.24
    named["Base Slope"].default_value = 1.32
    return layer.finish(graded.outputs[0])


def warm_highlights(look, scale):
    """Push only the bright tones toward the sun's colour."""
    layer = Layer("Warm highlights")
    bright = layer.ramp(layer.luminance(layer.image), 0.35, 1.6)
    return layer.finish(
        layer.mix("MULTIPLY", layer.image, (1.12, 1.0, 0.84, 1), bright)
    )


def grade(look, scale):
    """Set cool shadows against the warm sand, then rein in saturation."""
    layer = Layer("Colour grade")
    dark = layer.math(
        "SUBTRACT", 1.0, layer.ramp(layer.luminance(layer.image), 0.02, 0.4)
    )
    cooled = layer.mix("MULTIPLY", layer.image, (0.86, 1.0, 1.16, 1), dark)
    toned = layer.node("CompositorNodeHueSat", {"Image": cooled, "Saturation": 0.92})
    return layer.finish(toned.outputs[0])


def sharpening(look, scale):
    """Restore the fine edge the lens layer softened."""
    layer = Layer("Sharpening")
    soft = layer.blur(layer.image, 1.4 * scale)
    detail = layer.mix("SUBTRACT", layer.image, soft)
    return layer.finish(layer.mix("ADD", layer.image, detail, 0.45))


def grain(look, scale):
    """Add film grain that scales with exposure, last in the stack."""
    layer = Layer("Grain")
    place = layer.node("CompositorNodeImageCoordinates", {"Image": layer.image})
    frame = layer.node("CompositorNodeSceneTime")
    shifted = layer.node(
        "ShaderNodeVectorMath", {0: place.outputs["Pixel"]}, operation="ADD"
    )
    jump = layer.math("MULTIPLY", frame.outputs["Frame"], 173.3)
    layer.plug(shifted.inputs[1], jump)
    noise = layer.node(
        "ShaderNodeTexNoise",
        {"Vector": shifted.outputs[0], "Scale": 0.55 / scale, "Detail": 1.0},
    )
    swing = layer.math(
        "MULTIPLY", layer.math("SUBTRACT", noise.outputs[0], 0.5), look.grain * 6
    )
    return layer.finish(
        layer.mix("MULTIPLY", layer.image, layer.math("ADD", 1.0, swing))
    )


STACK = (
    local_levels,
    depth_levels,
    subject_exposure,
    density,
    fog,
    sun_flare,
    lens_flare,
    highlights,
    halation,
    lens,
    vignette,
    contrast,
    warm_highlights,
    grade,
    sharpening,
    grain,
)


def light_mix(tree, passes, look):
    """Denoise each light alone, set its exposure, and add them up."""
    total = None
    for name in LIGHTS:
        source = passes.outputs.get(f"Combined_{name}")
        if source is None:
            continue

        clean = tree.nodes.new("CompositorNodeDenoise")
        clean.label = f"Clean {name}"
        tree.links.new(source, clean.inputs["Image"])
        tree.links.new(passes.outputs["Denoising Albedo"], clean.inputs["Albedo"])
        tree.links.new(passes.outputs["Denoising Normal"], clean.inputs["Normal"])

        level = tree.nodes.new("CompositorNodeExposure")
        level.label = f"{name.capitalize()} level"
        level.inputs["Exposure"].default_value = look.exposure.get(name, 0.0)
        tree.links.new(clean.outputs[0], level.inputs["Image"])

        if total is None:
            total = level.outputs[0]
            continue
        add = tree.nodes.new("ShaderNodeMix")
        add.data_type = "RGBA"
        add.blend_type = "ADD"
        factor, first, second = [socket for socket in add.inputs if socket.enabled]
        factor.default_value = 1
        tree.links.new(total, first)
        tree.links.new(level.outputs[0], second)
        total = next(socket for socket in add.outputs if socket.enabled)
    return total


def subject_matte(tree, image, layer, name):
    node = tree.nodes.new("CompositorNodeCryptomatteV2")
    node.source = "IMAGE"
    node.image = image
    node.layer_name = f"{layer}.CryptoAsset"
    node.matte_id = name
    return node.outputs["Matte"]


def build(scene, exr, look):
    """Put the whole stack on the scene. Returns the layer nodes in order."""
    tree = bpy.data.node_groups.new("Finish", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    image = bpy.data.images.load(str(exr))
    passes = tree.nodes.new("CompositorNodeImage")
    passes.image = image

    # The raw mist carries the render's sampling noise into the fog.
    mist = tree.nodes.new("CompositorNodeDenoise")
    mist.label = "Clean mist"
    tree.links.new(passes.outputs["Mist"], mist.inputs["Image"])
    signals = {"Mist": mist.outputs[0]}
    if look.subject:
        signals["Matte"] = subject_matte(
            tree, image, scene.view_layers[0].name, look.subject
        )

    current = light_mix(tree, passes, look)
    scale = scene.render.resolution_x * scene.render.resolution_percentage / 192000
    layers = []
    for make in STACK:
        group = tree.nodes.new("CompositorNodeGroup")
        group.node_tree = make(look, scale)
        group.label = group.node_tree.name
        group.location = (300 * len(layers) + 900, 0)
        tree.links.new(current, group.inputs["Image"])
        for name, socket in signals.items():
            if name in group.inputs:
                tree.links.new(socket, group.inputs[name])
        current = group.outputs["Image"]
        layers.append(group)

    sink = tree.nodes.new("NodeGroupOutput")
    tree.links.new(current, sink.inputs[0])
    scene.compositing_node_group = tree
    return layers


def write_frame(scene, path):
    """Composite without rendering 3D, through the scene's view transform."""
    scene.render.use_compositing = True
    settings = scene.render.image_settings
    settings.media_type = "IMAGE"
    settings.file_format = "PNG"
    settings.color_depth = "16"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
