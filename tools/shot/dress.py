"""What a style makes a subject from: one function per kind of surface or shape.

A subject arrives with plain materials: a colour, a roughness and a metalness.
Each `*_surface` function rebuilds one material, and each `*_shape` function
changes one object. Neither knows which subject it works on.
"""

from math import pi, radians
from random import Random

import bmesh
import bpy
import numpy
from mathutils import Euler, Vector
from shot.finishes import Paint
from shot.world import blend, texture

# The real width of each scan in metres.
SCANS = {
    "asphalt_02": 2.0,
    "concrete_pavement": 2.0,
    "distressed_painted_planks": 1.6,
    "brown_planks_03": 1.2,
    "bark_brown_02": 0.8,
}


def repaint(material):
    """Empty a material and return it with the plain look it had, and its glow."""
    color = tuple(material.diffuse_color)
    paint = Paint.__new__(Paint)
    paint.material, paint.tree = material, material.node_tree
    paint.tree.nodes.clear()
    paint.shader = paint.tree.nodes.new("ShaderNodeBsdfPrincipled")
    output = paint.tree.nodes.new("ShaderNodeOutputMaterial")
    paint.tree.links.new(paint.shader.outputs[0], output.inputs["Surface"])
    coords = paint.tree.nodes.new("ShaderNodeTexCoord")
    paint.place = coords.outputs["Object"]

    paint.set("Base Color", color)
    paint.set("Roughness", material.roughness)
    paint.set("Metallic", material.metallic)
    glow = material.get("glow", 0.0)
    if glow:
        paint.set("Emission Color", color)
        paint.set("Emission Strength", glow)
    return paint, color


def scale_color(color, factor):
    return (*(min(1, channel * factor) for channel in color[:3]), 1)


def mean_color(image):
    """The average of a photograph in linear light."""
    values = numpy.empty(len(image.pixels), numpy.float32)
    image.pixels.foreach_get(values)
    return (values.reshape(-1, 4)[::97, :3] ** 2.2).mean(axis=0)


def box_scan(paint, name, short):
    """Project a scan from three sides, at its real size."""
    mapping = paint.tree.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = [1 / SCANS[name]] * 3
    paint.tree.links.new(paint.place, mapping.inputs["Vector"])
    socket = texture(paint.tree, name, short, mapping.outputs[0])
    socket.node.projection = "BOX"
    socket.node.projection_blend = 0.2
    return socket


def real_surface(material):
    """Real stuff in use: a scan's grain, worn edges, grime in gaps, uneven gloss.

    A subject that brings its own worn paint, as the Kestrel does, keeps it.
    """
    if "scan" not in material:
        return
    paint, color = repaint(material)
    scan = material.get("scan", "")
    own = paint.tree.nodes.new("ShaderNodeObjectInfo").outputs["Random"]
    base = blend(paint.tree, own, scale_color(color, 0.78), scale_color(color, 1.12))
    relief = paint.noise(70, 4)
    if scan:
        photo = box_scan(paint, scan, "diffuse")
        mean = mean_color(photo.node.image)
        grain = blend(paint.tree, 1, photo, (*(1 / mean), 1), "MULTIPLY")
        base = blend(paint.tree, 1, base, grain, "MULTIPLY")
        relief = box_scan(paint, scan, "height")

    grime = paint.math(
        "MULTIPLY", paint.recesses(0.12), paint.ramp(paint.noise(5), 0.3, 0.7, 0.4, 1)
    )
    base = blend(paint.tree, grime, base, scale_color((0.05, 0.042, 0.034), 1))
    stains = paint.ramp(paint.noise(1.4, 8, (1, 1, 0.4)), 0.5, 0.72, 0, 0.45)
    base = blend(paint.tree, stains, base, scale_color(color, 0.42))
    chips = paint.math(
        "MULTIPLY", paint.edges(0.012), paint.ramp(paint.noise(24), 0.5, 0.6)
    )
    base = blend(paint.tree, chips, base, scale_color((0.42, 0.37, 0.3), 1))

    paint.set("Base Color", base)
    rough = material.roughness
    paint.set(
        "Roughness",
        paint.ramp(paint.noise(9), 0.3, 0.7, rough * 0.75, min(1, rough * 1.3)),
    )
    paint.bump(relief, 0.004 if scan else 0.0012, 0.004)


def model_surface(material):
    """Hand-painted card and resin: brush strokes, and pale dry-brushed edges."""
    paint, color = repaint(material)
    strokes = paint.noise(16, 6, (1, 1, 7))
    base = blend(
        paint.tree, strokes, scale_color(color, 0.72), scale_color(color, 1.25)
    )
    wash = paint.recesses(0.09)
    base = blend(paint.tree, wash, base, scale_color(color, 0.22))
    pale = tuple(channel * 0.6 + 0.3 for channel in color[:3])
    base = blend(paint.tree, paint.edges(0.02), base, scale_color(pale, 1))
    paint.set("Base Color", base)
    paint.set("Metallic", 0.0)
    paint.set("Roughness", paint.ramp(paint.noise(12), 0.3, 0.7, 0.42, 0.68))
    paint.bump(strokes, 0.006, 0.01)


def clay_surface(material):
    """Plasticine: soft light under the skin, thumb dents and fingerprints."""
    paint, color = repaint(material)
    marble = paint.ramp(paint.noise(3, 3), 0.35, 0.65)
    base = blend(paint.tree, marble, scale_color(color, 0.86), scale_color(color, 1.1))
    paint.set("Base Color", base)
    paint.set("Metallic", 0.0)
    paint.set("Roughness", 0.5)
    paint.set("Subsurface Weight", 0.25)
    paint.set("Subsurface Scale", 0.04)
    paint.set("Subsurface Radius", (1, 0.6, 0.45))

    ridges = paint.tree.nodes.new("ShaderNodeTexWave")
    ridges.wave_type = "RINGS"
    ridges.inputs["Scale"].default_value = 7
    ridges.inputs["Distortion"].default_value = 7
    ridges.inputs["Detail"].default_value = 1
    ridges.inputs["Detail Scale"].default_value = 0.6
    paint.tree.links.new(paint.place, ridges.inputs["Vector"])
    pressed = paint.ramp(paint.noise(4.5, 2), 0.48, 0.62)
    prints = paint.math("MULTIPLY", ridges.outputs["Fac"], pressed)
    dents = paint.raised(paint.noise(5, 2), 0.16, paint.rounded(0.03))
    paint.set("Normal", paint.raised(prints, 0.02, dents))


def flat_surface(material):
    """One matte colour for a whole face, as in a game with no textures."""
    paint, _ = repaint(material)
    paint.set("Roughness", 0.95)
    paint.set("Metallic", 0.0)
    paint.set("Specular IOR Level", 0.1)


def cel_surface(material):
    """Colour and light only. The compositor cuts them into flat cells."""
    paint, color = repaint(material)
    if material.get("glow", 0.0):
        paint.set("Emission Strength", 1.0)
        return
    diffuse = paint.tree.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = color
    output = next(n for n in paint.tree.nodes if n.type == "OUTPUT_MATERIAL")
    paint.tree.links.new(diffuse.outputs[0], output.inputs["Surface"])


def painted_surface(material):
    """Oil paint: colour laid in dabs that each catch the light their own way.

    A backdrop gets broad, even strokes, so it stays behind the subject.
    """
    paint, color = repaint(material)
    backdrop = material.get("backdrop", False)
    scale, contrast, tilt = (0.9, 0.22, 0.12) if backdrop else (5, 0.7, 0.7)
    wander = paint.tree.nodes.new("ShaderNodeTexNoise")
    wander.inputs["Scale"].default_value = 3
    paint.tree.links.new(paint.place, wander.inputs["Vector"])
    bent = blend(paint.tree, 0.12, paint.place, wander.outputs["Color"])
    dabs = paint.tree.nodes.new("ShaderNodeTexVoronoi")
    dabs.inputs["Scale"].default_value = scale
    paint.tree.links.new(bent, dabs.inputs["Vector"])

    split = paint.tree.nodes.new("ShaderNodeSeparateColor")
    paint.tree.links.new(dabs.outputs["Color"], split.inputs[0])
    warm = tuple(channel * tint for channel, tint in zip(color, (1.4, 1.12, 0.75)))
    cool = tuple(channel * tint for channel, tint in zip(color, (0.62, 0.78, 1.2)))
    base = blend(
        paint.tree, split.outputs[0], scale_color(cool, 1), scale_color(warm, 1)
    )
    paint.set("Base Color", blend(paint.tree, contrast, color, base))
    paint.set("Roughness", 0.8)
    paint.set("Metallic", 0.0)

    normal = paint.tree.nodes.new("ShaderNodeNewGeometry").outputs["Normal"]
    push = paint.tree.nodes.new("ShaderNodeVectorMath")
    push.operation = "MULTIPLY_ADD"
    paint.tree.links.new(dabs.outputs["Color"], push.inputs[0])
    push.inputs[1].default_value = [tilt] * 3
    push.inputs[2].default_value = [-tilt / 2] * 3
    tilted = paint.tree.nodes.new("ShaderNodeVectorMath")
    paint.tree.links.new(normal, tilted.inputs[0])
    paint.tree.links.new(push.outputs[0], tilted.inputs[1])
    unit = paint.tree.nodes.new("ShaderNodeVectorMath")
    unit.operation = "NORMALIZE"
    paint.tree.links.new(tilted.outputs[0], unit.inputs[0])
    paint.set("Normal", unit.outputs[0])


def leaf_card():
    """One bent leaf, shared by every leaf of a crown."""
    mesh = bpy.data.meshes.get("Leaf")
    if mesh is None:
        mesh = bpy.data.meshes.new("Leaf")
        outline = [(0, 0, 0), (0.35, 0.4, 0.06), (0, 1, -0.05), (-0.35, 0.4, 0.06)]
        mesh.from_pydata(outline, [], [(0, 1, 2), (0, 2, 3)])
    return mesh


def leaves(item, size=0.085, count=1100):
    """Swap a ball of foliage for loose leaves, thickest near its surface."""
    random = Random(item.name)
    card = leaf_card()
    radius = max(item.dimensions) / 2
    points, faces = [], []
    for _ in range(count):
        out = Vector(random.gauss(0, 1) for _ in range(3)).normalized()
        spot = out * radius * random.uniform(0.45, 1.1)
        turn = Euler([random.uniform(-pi, pi) for _ in range(3)]).to_matrix()
        grown = size * random.uniform(0.6, 1.2)
        first = len(points)
        points += [spot + turn @ (vertex.co * grown) for vertex in card.vertices]
        faces += [
            [first + corner for corner in face.vertices] for face in card.polygons
        ]

    mesh = bpy.data.meshes.new(item.name)
    mesh.from_pydata(points, [], faces)
    mesh.materials.append(item.data.materials[0])
    item.data = mesh


def real_shape(item):
    if item.get("foliage"):
        leaves(item)


def model_shape(item):
    """A model maker's tree is coarse foam, not leaves."""
    if item.get("foliage"):
        leaves(item, 0.13, 700)


def one_color_each(item):
    """Split an object so that each piece has one material, as clay does."""
    used = sorted({face.material_index for face in item.data.polygons})
    if len(used) < 2:
        return [item]

    pieces = []
    whole = item.data
    for index in used:
        mesh = whole.copy()
        shell = bmesh.new()
        shell.from_mesh(mesh)
        others = [face for face in shell.faces if face.material_index != index]
        bmesh.ops.delete(shell, geom=others, context="FACES")
        shell.to_mesh(mesh)
        shell.free()

        piece = item if index == used[0] else item.copy()
        piece.data = mesh
        if piece is not item:
            bpy.context.scene.collection.objects.link(piece)
        finish = whole.materials[index]
        mesh.materials.clear()
        mesh.materials.append(finish)
        pieces.append(piece)
    return pieces


def is_open(mesh):
    """Whether a mesh has an edge with a face on one side only."""
    shell = bmesh.new()
    shell.from_mesh(mesh)
    found = any(edge.is_boundary for edge in shell.edges)
    shell.free()
    return found


def lumpy(item, coarse, size, depth):
    """Rebuild an object from cells of one size and push its skin about.

    Cells need a solid, so an open skin first gets a thickness.
    """
    if is_open(item.data):
        slab = item.modifiers.new("Slab", "SOLIDIFY")
        slab.thickness = coarse * 2.5
        slab.offset = -1

    skin = item.modifiers.new("One lump", "REMESH")
    skin.mode = "VOXEL"
    skin.voxel_size = coarse
    skin.use_smooth_shade = True
    relax = item.modifiers.new("Rubbed", "SMOOTH")
    relax.factor, relax.iterations = 0.5, 3

    cloud = bpy.data.textures.get("Hands") or bpy.data.textures.new("Hands", "CLOUDS")
    cloud.noise_scale = size
    push = item.modifiers.new("Pressed", "DISPLACE")
    push.texture = cloud
    push.texture_coords = "GLOBAL"
    push.strength = depth


def clay_shape(item):
    """Rolled and pressed by hand, so nothing is straight or quite even."""
    thin, _, long = sorted(item.dimensions)
    if thin < 0.012:
        return
    cell = max(thin / 5, long / 130, 0.008)
    if is_open(item.data):
        cell = max(long / 260, 0.012)
    for piece in one_color_each(item):
        lumpy(piece, cell, 0.24, min(0.11, thin * 0.6, cell * 4))


def painted_shape(item):
    """Loose edges, as a brush leaves them."""
    if item.get("foliage"):
        leaves(item, 0.19, 420)


def low_shape(item):
    """Few faces, each shaded flat.

    Collapsing edges mixes up the colours of a hull made of plates, so there
    each plate is flattened on its own.
    """
    for modifier in list(item.modifiers):
        if modifier.type == "BEVEL":
            item.modifiers.remove(modifier)
    faces = len(item.data.polygons)
    colors = {face.material_index for face in item.data.polygons}
    if len(colors) > 1:
        flat = item.modifiers.new("Flat plates", "DECIMATE")
        flat.decimate_type = "DISSOLVE"
        flat.angle_limit = radians(24)
        flat.delimit = {"MATERIAL"}
    elif faces > 40:
        fewer = item.modifiers.new("Few faces", "DECIMATE")
        fewer.ratio = max(24 / faces, 0.02)
    item.data.shade_flat()


def same_shape(item):
    """Leave the shape as the subject made it."""
