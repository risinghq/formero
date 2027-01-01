"""Finish a multilayer EXR with a stack of compositor layers.

Every layer is one node group with an image in and an image out. Mute the node
in Blender (M) to see the frame without that layer.
"""

from dataclasses import dataclass, field
from functools import reduce

import bpy
from shot.passes import LIGHTS
from shot.world import blend

BLACK = (0, 0, 0, 1)
LUMINANCE = (0.2126, 0.7152, 0.0722)

# What a layer may ask for beside the picture, and the pass that holds it. The
# second set is denoised first, because a layer that cuts it would cut the noise.
DRAWN = {
    "Tone": "Diffuse Color",
    "Normal": "Normal",
    "Depth": "Depth",
    "Emission": "Emission",
}
CLEANED = {"Mist": "Mist", "Heat": "Combined_haze", "Shade": "Diffuse Direct"}


@dataclass
class Look:
    """The creative settings of one shot. Exposures are in stops.

    `sun_at` is the sun's place in the frame, 0 to 1 from the lower left. Leave
    it empty when the sun is out of frame, and no beams are cast. `stack` is the
    layers to apply, in order. Without one the shot gets the filmed `STACK`.
    `flame` is the colour of fire by its brightness, as (stops, colour) pairs from
    dim to bright.
    """

    exposure: dict = field(default_factory=dict)
    tint: dict = field(default_factory=dict)
    flame: tuple = ()
    fog: float = 0.14
    fog_color: tuple = (0.86, 0.66, 0.5, 1)
    sun_at: tuple | None = None
    flare: float = 0.25
    subject: str = ""
    grain: float = 0.035
    vignette: float = 0.3
    printed: float = 0.0
    shimmer: float = 40
    wrap: float = 0.3
    stack: tuple | None = None


class Layer:
    """Build one node group and give short names to the nodes it uses."""

    def __init__(self, name, extra=(), colors=()):
        self.tree = bpy.data.node_groups.new(name, "CompositorNodeTree")
        interface = self.tree.interface
        interface.new_socket("Image", in_out="INPUT", socket_type="NodeSocketColor")
        for label in extra:
            interface.new_socket(label, in_out="INPUT", socket_type="NodeSocketFloat")
        for label in colors:
            interface.new_socket(label, in_out="INPUT", socket_type="NodeSocketColor")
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


def heat_haze(look, scale):
    """Shimmer and soften whatever is seen through the hot air of the jets."""
    layer = Layer("Heat haze", ["Heat"])
    heat = layer.ramp(layer.source.outputs["Heat"], 0.02, 0.9)
    place = layer.node("CompositorNodeImageCoordinates", {"Image": layer.image})
    drift = layer.node("CompositorNodeSceneTime").outputs["Frame"]

    pushes = []
    for seed in (0, 1):
        noise = layer.node(
            "ShaderNodeTexNoise",
            {
                "Vector": place.outputs["Pixel"],
                "W": layer.math("ADD", layer.math("MULTIPLY", drift, 0.45), seed * 50),
                "Scale": 0.018 / scale,
                "Detail": 2.0,
            },
            noise_dimensions="4D",
        )
        swing = layer.math("SUBTRACT", noise.outputs[0], 0.5)
        pushes.append(
            layer.math(
                "MULTIPLY", layer.math("MULTIPLY", swing, heat), look.shimmer * scale
            )
        )
    push = layer.node("ShaderNodeCombineXYZ", {"X": pushes[0], "Y": pushes[1]})
    bent = layer.node(
        "CompositorNodeDisplace",
        {
            "Image": layer.image,
            "Displacement": push.outputs[0],
            "Extension X": "Extend",
            "Extension Y": "Extend",
        },
    )
    soft = layer.blur(bent.outputs[0], 2.2 * scale)
    return layer.finish(layer.mix("MIX", bent.outputs[0], soft, heat))


def light_wrap(look, scale):
    """Let the light behind the subject spill round its edge."""
    layer = Layer("Light wrap", ["Matte"])
    matte = layer.source.outputs["Matte"]
    behind = layer.mix(
        "MULTIPLY", layer.image, BLACK, layer.math("MINIMUM", matte, 1.0)
    )
    spill = layer.blur(behind, 10 * scale)
    inside = layer.math("MULTIPLY", matte, look.wrap, clamp=True)
    return layer.finish(layer.mix("ADD", layer.image, spill, inside))


def sun_flare(look, scale):
    """Spill the sun across the lens as soft beams. Lamps and glints cast none."""
    layer = Layer("Sun flare", ["Mist"])
    if look.sun_at is None:
        return layer.finish(layer.image)

    # Mist sees through smoke, so a bright blast before the sky casts beams too.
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
    """Set the print's brightness, then its contrast, in linear light."""
    layer = Layer("Contrast")
    graded = layer.node("CompositorNodeColorBalance", {"Image": layer.image})
    graded.inputs["Type"].default_value = "Offset/Power/Slope (ASC-CDL)"
    named = {socket.identifier: socket for socket in graded.inputs}
    named["Base Power"].default_value = 1.36
    named["Base Slope"].default_value = 1.5 * 2**look.printed
    return layer.finish(graded.outputs[0])


def warm_highlights(look, scale):
    """Push only the bright tones toward the sun's colour."""
    layer = Layer("Warm highlights")
    bright = layer.ramp(layer.luminance(layer.image), 0.35, 1.6)
    return layer.finish(
        layer.mix("MULTIPLY", layer.image, (1.04, 1.0, 0.95, 1), bright)
    )


def grade(look, scale):
    """Set cool shadows against the warm sand, then rein in saturation."""
    layer = Layer("Colour grade")
    dark = layer.math(
        "SUBTRACT", 1.0, layer.ramp(layer.luminance(layer.image), 0.02, 0.4)
    )
    cooled = layer.mix("MULTIPLY", layer.image, (0.93, 1.0, 1.07, 1), dark)
    toned = layer.node("CompositorNodeHueSat", {"Image": cooled, "Saturation": 1.02})
    return layer.finish(toned.outputs[0])


def sharpening(look, scale):
    """Restore the fine edge the lens layer softened."""
    layer = Layer("Sharpening")
    # A lamp far above white would ring black, so it counts as white here.
    capped = layer.mix("DARKEN", layer.image, (1, 1, 1, 1))
    detail = layer.mix("SUBTRACT", capped, layer.blur(capped, 1.4 * scale))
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


def cells(look, scale):
    """Cut the light into two flat tones for each colour, as a cel painter does.

    The renderer hands over colour and light apart, so the cut follows every cast
    shadow and works in Cycles, which has no Shader to RGB node.
    """
    layer = Layer("Cells", colors=["Shade", "Tone", "Emission"])
    light = layer.luminance(layer.source.outputs["Shade"])
    lit = layer.ramp(light, 0.4, 0.46)
    tone = layer.mix("MIX", (0.42, 0.4, 0.66, 1), (1.04, 1.02, 0.97, 1), lit)
    flat = layer.mix("MULTIPLY", layer.source.outputs["Tone"], tone)
    return layer.finish(layer.mix("ADD", flat, layer.source.outputs["Emission"]))


def ink(look, scale):
    """Draw a line where the surface turns, the depth jumps or the colour changes."""
    layer = Layer("Ink", ["Depth"], ["Normal", "Tone"])

    def edges(signal, kind, start, end):
        found = layer.node("CompositorNodeFilter", {"Image": signal, "Type": kind})
        size = layer.math("ABSOLUTE", layer.luminance(found.outputs[0]))
        return layer.ramp(size, start, end)

    # One over the depth changes evenly across any flat surface, so its second
    # difference is zero there, even on a floor seen at a low angle.
    near = layer.math("DIVIDE", 10.0, layer.source.outputs["Depth"])
    lines = (
        edges(layer.source.outputs["Normal"], "Sobel", 1.0, 2.6),
        edges(near, "Laplace", 0.02, 0.06),
        edges(layer.source.outputs["Tone"], "Sobel", 0.35, 0.9),
    )
    line = layer.math("MAXIMUM", layer.math("MAXIMUM", *lines[:2]), lines[2])
    spread = layer.math("MULTIPLY", layer.blur(line, 1.2 * scale), 1.7, clamp=True)
    return layer.finish(layer.mix("MIX", layer.image, (0.018, 0.012, 0.03, 1), spread))


def brush(look, scale):
    """Gather the picture into strokes that run along its forms."""
    layer = Layer("Brush")
    strokes = layer.image
    for size in (11, 5):
        filtered = layer.node(
            "CompositorNodeKuwahara",
            {"Image": strokes, "Size": size * scale, "Type": "Anisotropic"},
        )
        strokes = filtered.outputs[0]
    rich = layer.node("CompositorNodeHueSat", {"Image": strokes, "Saturation": 1.18})
    return layer.finish(rich.outputs[0])


def canvas(look, scale):
    """Show the ridges of the paint and the weave under it."""
    layer = Layer("Canvas")
    light = layer.luminance(layer.image)
    ridges = layer.math("SUBTRACT", light, layer.blur(light, 1.6 * scale))
    place = layer.node("CompositorNodeImageCoordinates", {"Image": layer.image})
    split = layer.node("ShaderNodeSeparateXYZ", {"Vector": place.outputs["Pixel"]})
    threads = [
        layer.math("SINE", layer.math("MULTIPLY", split.outputs[axis], 1.7 / scale))
        for axis in ("X", "Y")
    ]
    weave = layer.math("MULTIPLY", layer.math("MULTIPLY", *threads), 0.035)
    relief = layer.math("ADD", layer.math("MULTIPLY", ridges, 1.6), weave)
    return layer.finish(
        layer.mix("MULTIPLY", layer.image, layer.math("ADD", 1.0, relief))
    )


STACK = (
    local_levels,
    depth_levels,
    subject_exposure,
    density,
    fog,
    heat_haze,
    light_wrap,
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


def flame_color(stops):
    """Color fire by its brightness alone: deep red, then orange, then pale yellow.

    Soot dims a hot flame without cooling its hue, and a dim yellow looks olive.
    """
    layer = Layer("Flame color")
    light = layer.luminance(layer.image)
    level = layer.math("LOGARITHM", layer.math("ADD", light, 1e-5), 2)

    first, last = stops[0][0], stops[-1][0]
    ramp = layer.node("ShaderNodeValToRGB")
    span = layer.math("DIVIDE", layer.math("SUBTRACT", level, first), last - first)
    layer.plug(ramp.inputs[0], span)
    marks = ramp.color_ramp.elements
    marks[0].color, marks[1].color = stops[0][1], stops[-1][1]
    for level, color in stops[1:-1]:
        marks.new((level - first) / (last - first)).color = color
    return layer.finish(layer.mix("MULTIPLY", ramp.outputs[0], light))


def light_mix(tree, passes, look):
    """Denoise each light alone and set its exposure and tint. Returns them by name.

    The surface's colour and normal guide the denoiser, or it wipes out fine
    texture. In dust and motion blur those guides are noise themselves, so they
    must be denoised first. Used raw, they put their noise in the picture.
    """
    lights = {}
    for name in LIGHTS:
        source = passes.outputs.get(f"Combined_{name}")
        if source is None:
            continue

        clean = tree.nodes.new("CompositorNodeDenoise")
        clean.label = f"Clean {name}"
        clean.inputs["Prefilter"].default_value = "Accurate"
        tree.links.new(source, clean.inputs["Image"])
        for guide in ("Albedo", "Normal"):
            tree.links.new(passes.outputs[f"Denoising {guide}"], clean.inputs[guide])

        level = tree.nodes.new("CompositorNodeExposure")
        level.label = f"{name.capitalize()} level"
        level.inputs["Exposure"].default_value = look.exposure.get(name, 0.0)
        tree.links.new(clean.outputs[0], level.inputs["Image"])

        color = level.outputs[0]
        if name == "fire" and look.flame:
            flame = tree.nodes.new("CompositorNodeGroup")
            flame.node_tree = flame_color(look.flame)
            tree.links.new(color, flame.inputs["Image"])
            color = flame.outputs["Image"]

        tint = look.tint.get(name, (1, 1, 1, 1))
        lights[name] = blend(tree, 1, color, tint, "MULTIPLY")
    return lights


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

    signals = {
        name: passes.outputs[source]
        for name, source in DRAWN.items()
        if source in passes.outputs
    }
    for name, source in CLEANED.items():
        if source in passes.outputs:
            clean = tree.nodes.new("CompositorNodeDenoise")
            clean.label = f"Clean {name.lower()}"
            tree.links.new(passes.outputs[source], clean.inputs["Image"])
            signals[name] = clean.outputs[0]
    if look.subject:
        signals["Matte"] = subject_matte(
            tree, image, scene.view_layers[0].name, look.subject
        )

    lights = light_mix(tree, passes, look)
    current = reduce(
        lambda total, light: blend(tree, 1, total, light, "ADD"), lights.values()
    )
    scale = scene.render.resolution_x * scene.render.resolution_percentage / 192000
    layers = []
    for make in STACK if look.stack is None else look.stack:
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
