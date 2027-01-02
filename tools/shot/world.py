"""Build the desert canyon from scanned rock, at the size the scans were taken.

The aircraft flies along Y through a wash at X = 0. Distances are in metres.
"""

import math
from random import Random

import bmesh
import bpy
from mathutils import Euler, Vector, noise
from shot.assets import STORE
from shot.passes import use_light

SUN = Euler((math.radians(62), 0, math.radians(112)))
# Measured on photographs of Death Valley: the ground there is a pale buff with a
# saturation near 0.2. Warmth in the picture comes from the sun, not the dirt.
DUST = (0.36, 0.3, 0.235, 1)

# The scans come from grey granite. Iron stains some rocks and leaves others, so
# each one takes its own mix of these two.
RUST = (0.84, 0.76, 0.66, 1)
GREY = (0.62, 0.61, 0.6, 1)

# The cliff scans are open shells with a ragged lower rim. This share of a metre
# per unit of scale puts the rim underground.
BURIED = 1.9

# Each tier of the canyon: where its face stands, how high its foot is above the
# ground, how large its scans are, and how much of its height has worn away.
# The sun stands low over the right wall, so a tall one would shade the wash.
TIERS = {
    -1: (
        (33, -3, (1.45, 1.75), 0.0),
        (46, 6, (1.4, 1.7), 0.25),
        (62, 14, (1.7, 2.2), 0.4),
    ),
    1: ((38, -3, (1.45, 1.75), 0.0), (54, 2, (1.5, 1.8), 0.3)),
}
CANYON = (-150, 430)

# The height in metres between the lowest and the highest grain of the ground.
RELIEF = 0.11


def height(x, y):
    """Ground level: a flat wash that rises into rough banks."""
    bank = max(0.0, abs(x - 5 * math.sin(y / 38)) - 9)
    rise = 7 * (1 - math.exp(-((bank / 26) ** 2)))
    drift = 0.5 * noise.noise(Vector((x / 14, y / 19, 3)))
    ripple = 0.09 * noise.noise(Vector((x / 1.7, y / 2.3, 8)))
    return rise + drift + ripple + eroded(x, y)


def eroded(x, y):
    """What floods cut and left: narrow channels down the wash, and low lumps."""
    wander = 1.3 * noise.noise(Vector((x / 6, y / 6, 21)))
    channel = 1 - abs(noise.noise(Vector((x / 2.6 + wander, y / 11, 31)))) * 2
    cut = 0.2 * max(0.0, channel) ** 5
    lumps = 0.07 * noise.fractal(Vector((x / 0.9, y / 0.9, 41)), 1.0, 2.1, 3)
    return lumps - cut


def texture(tree, name, short, vector):
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(
        str((STORE / name / f"{short}.jpg").resolve()), check_existing=True
    )
    if short != "diffuse":
        node.image.colorspace_settings.name = "Non-Color"
    tree.links.new(vector, node.inputs["Vector"])
    return node.outputs["Color"]


def scaled(tree, coords, size, turn):
    node = tree.nodes.new("ShaderNodeMapping")
    node.inputs["Scale"].default_value = (1 / size, 1 / size, 1)
    node.inputs["Rotation"].default_value = (0, 0, turn)
    tree.links.new(coords, node.inputs["Vector"])
    return node.outputs[0]


def blend(tree, factor, first, second, mode="MIX"):
    node = tree.nodes.new("ShaderNodeMix")
    node.data_type = "RGBA"
    node.blend_type = mode
    sockets = [socket for socket in node.inputs if socket.enabled]
    for socket, value in zip(sockets, (factor, first, second)):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value
    return next(socket for socket in node.outputs if socket.enabled)


def smooth_range(tree, value, start, end, low=0.0, high=1.0):
    node = tree.nodes.new("ShaderNodeMapRange")
    node.interpolation_type = "SMOOTHSTEP"
    limits = {"From Min": start, "From Max": end, "To Min": low, "To Max": high}
    for name, number in limits.items():
        node.inputs[name].default_value = number
    tree.links.new(value, node.inputs["Value"])
    return node.outputs[0]


def patches(tree, coords, size, start=0.42, end=0.58):
    """Ragged areas `size` metres wide. A higher `start` makes them rarer."""
    node = tree.nodes.new("ShaderNodeTexNoise")
    node.inputs["Scale"].default_value = 1 / size
    node.inputs["Detail"].default_value = 6
    tree.links.new(coords, node.inputs["Vector"])
    return smooth_range(tree, node.outputs[0], start, end)


def reckon(tree, operation, first, second=0.0):
    node = tree.nodes.new("ShaderNodeMath")
    node.operation = operation
    for socket, value in zip(node.inputs, (first, second), strict=False):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value
    return node.outputs[0]


def tyre_tracks(tree, coords):
    """Two ruts that wind up the wash, worn away here and there."""
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(coords, split.inputs[0])
    bend = reckon(tree, "SINE", reckon(tree, "DIVIDE", split.outputs["Y"], 15))
    middle = reckon(tree, "MULTIPLY", bend, 2.4)
    across = reckon(tree, "SUBTRACT", split.outputs["X"], middle)
    from_middle = reckon(tree, "ABSOLUTE", across)
    from_rut = reckon(tree, "ABSOLUTE", reckon(tree, "SUBTRACT", from_middle, 0.82))
    rut = smooth_range(tree, from_rut, 0.1, 0.2, 1, 0)
    return reckon(tree, "MULTIPLY", rut, patches(tree, coords, 5, 0.36, 0.5))


def sand():
    """Ground with a history: gravel, dried mud, stains and tyre tracks.

    The scans lie at unrelated sizes, so none of them repeats visibly.
    """
    material = bpy.data.materials.new("Wash")
    tree = material.node_tree
    shader = tree.nodes["Principled BSDF"]
    coords = tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    fine = scaled(tree, coords, 2.48, 0.0)
    broad = scaled(tree, coords, 5.3, 0.9)
    dried = scaled(tree, coords, 3.1, 0.4)
    trail = patches(tree, coords, 3.5)
    mud = patches(tree, coords, 7, 0.52, 0.57)
    tracks = tyre_tracks(tree, coords)

    def surface(short):
        crust = texture(tree, "mud_cracked_dry_03", short, dried)
        if short == "diffuse":
            # The scan is half as bright again as the sand, and burns out in the sun.
            crust = blend(tree, 1, crust, (0.62, 0.6, 0.57, 1), "MULTIPLY")
        loose = blend(
            tree,
            trail,
            texture(tree, "gravelly_sand", short, fine),
            texture(tree, "rocky_trail_02", short, broad),
        )
        return blend(tree, mud, loose, crust)

    muted = tree.nodes.new("ShaderNodeHueSaturation")
    muted.inputs["Saturation"].default_value = 0.6
    tree.links.new(surface("diffuse"), muted.inputs["Color"])
    # Old floods leave pale silt, dark gravel and a little iron.
    tone = blend(
        tree, patches(tree, coords, 21), (1.0, 0.95, 0.86, 1), (0.62, 0.57, 0.53, 1)
    )
    iron = patches(tree, coords, 11, 0.54, 0.7)
    tone = blend(tree, iron, tone, (0.82, 0.6, 0.44, 1))
    stain = patches(tree, coords, 1.3, 0.55, 0.72)
    tone = blend(tree, reckon(tree, "MULTIPLY", stain, 0.4), tone, (0.4, 0.36, 0.34, 1))
    tone = blend(
        tree, reckon(tree, "MULTIPLY", tracks, 0.45), tone, (0.45, 0.4, 0.36, 1)
    )
    color = blend(tree, 1, muted.outputs[0], tone, "MULTIPLY")
    tree.links.new(color, shader.inputs["Base Color"])
    tree.links.new(surface("rough"), shader.inputs["Roughness"])

    pressed = reckon(tree, "MULTIPLY", tracks, 0.8)
    relief = reckon(tree, "SUBTRACT", surface("height"), pressed)
    # Real geometry, so that pebbles and crust cast shadows under a low sun.
    raised = tree.nodes.new("ShaderNodeDisplacement")
    raised.inputs["Midlevel"].default_value = 0.4
    raised.inputs["Scale"].default_value = RELIEF
    tree.links.new(relief, raised.inputs["Height"])
    output = next(node for node in tree.nodes if node.type == "OUTPUT_MATERIAL")
    tree.links.new(raised.outputs[0], output.inputs["Displacement"])
    material.displacement_method = "BOTH"
    return material


def patch(name, material, center, size, step, drop=0.0, hole=None):
    """A square of ground. `hole` is the (center, size) of a finer one inside it.

    The two overlap by a cell or so. Ground laid lower under a finer patch would
    leave every stone beyond that patch in the air.
    """
    count = int(size / step)
    vertices = []
    for row in range(count + 1):
        for column in range(count + 1):
            x = center[0] + (column / count - 0.5) * size
            y = center[1] + (row / count - 0.5) * size
            vertices.append((x, y, height(x, y) - drop))

    faces = []
    for row in range(count):
        for column in range(count):
            corner = row * (count + 1) + column
            if hole and inside(vertices[corner], hole, 2 * step):
                continue
            faces.append((corner, corner + 1, corner + count + 2, corner + count + 1))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    mesh.shade_smooth()
    ground = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ground)
    return ground


def dice(ground):
    """Split the ground into pieces a few pixels wide, for its relief to move."""
    relief = ground.modifiers.new("Relief", "SUBSURF")
    relief.subdivision_type = "SIMPLE"
    relief.use_adaptive_subdivision = True
    relief.adaptive_pixel_size = 2.5


def inside(point, square, margin):
    (x, y), size = square
    reach = size / 2 - margin
    return abs(point[0] - x) < reach and abs(point[1] - y) < reach


def principled(material):
    tree = material.node_tree
    shader = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
    return tree, shader


def bare_rock(material):
    """Take the moss and grass out of a scan, and leave its light and dark."""
    tree, shader = principled(material)
    socket = shader.inputs["Base Color"]
    grey = tree.nodes.new("ShaderNodeHueSaturation")
    grey.inputs["Saturation"].default_value = 0.25
    grey.inputs["Value"].default_value = 1.5
    tree.links.new(socket.links[0].from_socket, grey.inputs["Color"])
    tree.links.new(grey.outputs[0], socket)


def hide_back(material):
    """Keep the lens from seeing into the open back of a scan.

    The back still casts its shadow, or the sun would shine through the wall.
    """
    tree, shader = principled(material)
    back = tree.nodes.new("ShaderNodeNewGeometry").outputs["Backfacing"]
    lens = tree.nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"]
    unseen = tree.nodes.new("ShaderNodeMath")
    unseen.operation = "MULTIPLY"
    tree.links.new(back, unseen.inputs[0])
    tree.links.new(lens, unseen.inputs[1])

    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    either = tree.nodes.new("ShaderNodeMixShader")
    surface = shader.outputs[0].links[0].to_socket
    tree.links.new(unseen.outputs[0], either.inputs[0])
    tree.links.new(shader.outputs[0], either.inputs[1])
    tree.links.new(clear.outputs[0], either.inputs[2])
    tree.links.new(either.outputs[0], surface)


def strata(material):
    """Lay beds of rock across every piece of a wall.

    The beds follow height in the world, so they run on from one scan to the
    next. Hard beds stand out from the soft ones.
    """
    tree, shader = principled(material)
    place = tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    beds = tree.nodes.new("ShaderNodeMapping")
    beds.inputs["Scale"].default_value = (0.012, 0.012, 0.42)
    tree.links.new(place, beds.inputs["Vector"])
    layers = tree.nodes.new("ShaderNodeTexNoise")
    layers.inputs["Scale"].default_value = 1
    layers.inputs["Detail"].default_value = 4
    layers.inputs["Roughness"].default_value = 0.62
    tree.links.new(beds.outputs[0], layers.inputs["Vector"])

    tones = tree.nodes.new("ShaderNodeValToRGB")
    tones.color_ramp.elements[0].position = 0.36
    tones.color_ramp.elements[0].color = (0.36, 0.31, 0.29, 1)
    tones.color_ramp.elements[1].position = 0.66
    tones.color_ramp.elements[1].color = (1, 0.95, 0.87, 1)
    for position, bed in (
        (0.45, (0.62, 0.59, 0.57, 1)),
        (0.51, (0.84, 0.64, 0.5, 1)),
        (0.57, (0.7, 0.66, 0.6, 1)),
    ):
        tones.color_ramp.elements.new(position).color = bed
    tree.links.new(layers.outputs[0], tones.inputs["Fac"])
    color = shader.inputs["Base Color"]
    bedded = blend(tree, 1, color.links[0].from_socket, tones.outputs[0], "MULTIPLY")

    # Water runs down a face and leaves a dark varnish in long streaks.
    streaks = tree.nodes.new("ShaderNodeMapping")
    streaks.inputs["Scale"].default_value = (1, 1, 0.12)
    tree.links.new(place, streaks.inputs["Vector"])
    varnish = patches(tree, streaks.outputs[0], 3.2, 0.5, 0.68)
    varnish = reckon(tree, "MULTIPLY", varnish, 0.6)
    tree.links.new(blend(tree, varnish, bedded, (0.07, 0.058, 0.052, 1)), color)

    ledges = tree.nodes.new("ShaderNodeBump")
    ledges.inputs["Distance"].default_value = 1.2
    ledges.inputs["Strength"].default_value = 0.6
    tree.links.new(layers.outputs[0], ledges.inputs["Height"])
    normal = shader.inputs["Normal"]
    if normal.is_linked:
        tree.links.new(normal.links[0].from_socket, ledges.inputs["Normal"])
    tree.links.new(ledges.outputs[0], normal)


def bank_sand(material, low, high):
    """Cover the foot of a scan with sand, between two heights of its own."""
    tree, shader = principled(material)
    socket = shader.inputs["Base Color"]
    if not socket.is_linked:
        return

    place = tree.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(place, split.inputs[0])
    ragged = tree.nodes.new("ShaderNodeTexNoise")
    ragged.inputs["Scale"].default_value = 2 / (high - low)
    ragged.inputs["Detail"].default_value = 5
    tree.links.new(place, ragged.inputs["Vector"])
    level = tree.nodes.new("ShaderNodeMath")
    level.operation = "MULTIPLY_ADD"
    level.inputs[1].default_value = high - low
    tree.links.new(ragged.outputs[0], level.inputs[0])
    tree.links.new(split.outputs["Z"], level.inputs[2])

    cover = tree.nodes.new("ShaderNodeMapRange")
    cover.interpolation_type = "SMOOTHSTEP"
    cover.inputs["From Min"].default_value = low + (high - low) * 0.5
    cover.inputs["From Max"].default_value = high + (high - low) * 0.5
    cover.inputs["To Min"].default_value = 0.75
    cover.inputs["To Max"].default_value = 0
    tree.links.new(level.outputs[0], cover.inputs["Value"])
    rock = socket.links[0].from_socket
    tree.links.new(blend(tree, cover.outputs[0], rock, DUST), socket)


def wear(material, radius):
    """Round the edges of a boulder and chip them pale, as sand and falls do.

    The mesh stays as it is. `radius` is how far from an edge the wear reaches.
    """
    tree, shader = principled(material)
    color, normal = shader.inputs["Base Color"], shader.inputs["Normal"]
    if not color.is_linked:
        return

    place = tree.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    chips = tree.nodes.new("ShaderNodeTexNoise")
    chips.inputs["Scale"].default_value = 0.5 / radius
    chips.inputs["Detail"].default_value = 5
    tree.links.new(place, chips.inputs["Vector"])

    rounded = tree.nodes.new("ShaderNodeBevel")
    rounded.samples = 4
    tree.links.new(
        reckon(tree, "MULTIPLY", chips.outputs[0], 2 * radius), rounded.inputs["Radius"]
    )
    if normal.is_linked:
        tree.links.new(normal.links[0].from_socket, rounded.inputs["Normal"])

    flat = tree.nodes.new("ShaderNodeBevel")
    flat.samples = 4
    flat.inputs["Radius"].default_value = radius
    turned = tree.nodes.new("ShaderNodeVectorMath")
    turned.operation = "DOT_PRODUCT"
    tree.links.new(flat.outputs[0], turned.inputs[0])
    face = tree.nodes.new("ShaderNodeNewGeometry").outputs["Normal"]
    tree.links.new(face, turned.inputs[1])
    bare = smooth_range(tree, turned.outputs["Value"], 0.99, 0.9, 0, 0.45)
    bare = reckon(tree, "MULTIPLY", bare, chips.outputs[0])
    rock = color.links[0].from_socket
    tree.links.new(blend(tree, bare, rock, DUST), color)

    pits = tree.nodes.new("ShaderNodeBump")
    pits.inputs["Distance"].default_value = radius
    pits.inputs["Strength"].default_value = 0.35
    tree.links.new(chips.outputs[0], pits.inputs["Height"])
    tree.links.new(rounded.outputs[0], pits.inputs["Normal"])
    tree.links.new(pits.outputs[0], normal)


def settle_dust(material, amount):
    """Lay the wash's own dust on faces that look up, thinly on the rest."""
    tree, shader = principled(material)
    socket = shader.inputs["Base Color"]
    if not socket.is_linked:
        return

    normal = tree.nodes.new("ShaderNodeNewGeometry").outputs["Normal"]
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(normal, split.inputs[0])
    cover = tree.nodes.new("ShaderNodeMapRange")
    cover.inputs["From Min"].default_value = 0.2
    cover.inputs["From Max"].default_value = 0.95
    cover.inputs["To Min"].default_value = amount * 0.4
    cover.inputs["To Max"].default_value = amount
    tree.links.new(split.outputs["Z"], cover.inputs["Value"])

    own = tree.nodes.new("ShaderNodeObjectInfo").outputs["Random"]
    stain = blend(tree, own, RUST, GREY)
    scan = blend(tree, 1, socket.links[0].from_socket, stain, "MULTIPLY")
    tree.links.new(blend(tree, cover.outputs[0], scan, DUST), socket)


def load(name, dust=0.0):
    """Import a scan and return its meshes, each standing on its own origin."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str((STORE / name / f"{name}.gltf").resolve()))
    added = [item for item in bpy.data.objects if item not in before]

    meshes = []
    for item in added:
        if item.type != "MESH":
            continue
        mesh = item.data
        mesh.transform(item.matrix_world)
        points = [vertex.co for vertex in mesh.vertices]
        low = Vector([min(point[axis] for point in points) for axis in range(3)])
        high = Vector([max(point[axis] for point in points) for axis in range(3)])
        middle = (low + high) / 2
        for vertex in mesh.vertices:
            vertex.co -= Vector((middle.x, middle.y, low.z))
        meshes.append(mesh)

    if dust:
        for material in {slot for mesh in meshes for slot in mesh.materials}:
            settle_dust(material, dust)

    for item in added:
        bpy.data.objects.remove(item)
    return meshes


def whole(mesh):
    """Weld a rock along its texture seams and close its open underside.

    Shaping pulls an unwelded seam apart, and the lens sees black through the
    crack or up into the hollow shell.
    """
    shape = bmesh.new()
    shape.from_mesh(mesh)
    bmesh.ops.remove_doubles(shape, verts=shape.verts, dist=1e-4 * max(extent(mesh)))
    rim = [edge for edge in shape.edges if edge.is_boundary]
    bmesh.ops.holes_fill(shape, edges=rim, sides=0)
    shape.to_mesh(mesh)
    shape.free()

    # The imported normals belong to the split mesh.
    kept = mesh.attributes.get("custom_normal")
    if kept:
        mesh.attributes.remove(kept)
    mesh.shade_smooth()
    return mesh


def broken(mesh, seed):
    """A copy of a boulder with its flat faces weathered out of true.

    The scans are of split granite, whose planes read as cut blocks once they
    stand many metres tall. Each copy is squashed, hollowed and chipped its own way.
    """
    rock = mesh.copy()
    size = max(extent(mesh))
    random = Random(seed)
    squash = [random.uniform(0.75, 1.2) for _ in range(3)]
    shift = Vector((seed * 7.3, seed * 3.1, seed * 5.7))
    for vertex, normal in zip(rock.vertices, [v.normal.copy() for v in mesh.vertices]):
        spot = vertex.co / size
        hollow = noise.noise(spot * 2.3 + shift)
        # Soft beds weather back between hard ones, and leave ledges.
        bed = abs(noise.noise(Vector((spot.x, spot.y, spot.z * 9)) + shift))
        chipped = noise.ridged_multi_fractal(spot * 5 + shift, 0.9, 2.1, 4, 1.0, 2.0)
        push = 0.07 * hollow - 0.035 * bed - 0.007 * chipped
        moved = vertex.co + normal * push * size
        vertex.co = [moved[axis] * squash[axis] for axis in range(3)]
    return rock


def place(mesh, x, y, scale, turn, sink=0.12, tilt=(0, 0)):
    """Stand a scan on the ground, sunk a little so no edge floats."""
    item = bpy.data.objects.new(mesh.name, mesh)
    item.scale = (scale, scale, scale)
    item.rotation_euler = (tilt[0], tilt[1], turn)
    item.location = (x, y, height(x, y) - sink * scale)
    bpy.context.collection.objects.link(item)
    return item


def seat(rock):
    """Lower a rock until the ground covers the raised edge of its base.

    A tilted block, or one on a slope, otherwise shows the lens its underside.
    """
    turn = rock.rotation_euler.to_matrix()
    reach = rock.dimensions * 0.5 * 0.75
    gap = 0.0
    for step in range(8):
        angle = math.tau * step / 8
        rim = Vector((reach.x * math.cos(angle), reach.y * math.sin(angle), 0))
        edge = rock.location + turn @ rim
        gap = max(gap, edge.z - height(edge.x, edge.y))
    rock.location.z -= gap


def talus(random, meshes, near, far):
    """Fallen rock along the foot of both walls, from house-sized to rubble.

    Rock breaks by a power law: for each large block there are many small ones.
    """
    fallen = []
    for side in (-1, 1):
        for _ in range(900):
            fall = random.random()
            x = side * (32 - 12 * fall**1.5)
            size = min(0.22 / (1 - random.random()) ** 0.62, 3.6 - 2 * fall)
            # A large block comes to rest flatter than a small one.
            lean = 0.45 / (1 + size / 2)
            tilt = (random.gauss(0, lean), random.gauss(0, lean))
            turn = random.uniform(0, math.tau)
            mesh = random.choice(meshes)
            y = random.uniform(near, far)
            rock = place(mesh, x, y, size, turn, 0.3, tilt)
            if size > 0.8:
                seat(rock)
            fallen.append(rock)
    return fallen


def extent(mesh):
    """The length, depth and height of a mesh."""
    corners = [
        [pick(vertex.co[axis] for vertex in mesh.vertices) for axis in range(3)]
        for pick in (min, max)
    ]
    return Vector(corners[1]) - Vector(corners[0])


def tier(random, faces, side, stand, lift, sizes, fallen):
    """Run one storey of cliff down a side of the canyon.

    `fallen` is the share of its height that the lowest stretch has lost. `faces` pairs each scan with its extent. Neighbours overlap, so their open
    ends stay hidden inside each other. Returns where each scan ends.
    """
    ends = []
    y = CANYON[0] + random.uniform(-30, 0)
    while y < CANYON[1]:
        mesh, size = random.choice(faces)
        scale = random.uniform(*sizes)
        length, depth = size.x * scale, size.y * scale
        x = side * (stand + depth / 2 + random.uniform(-3, 3))
        middle = y + length / 2
        turn = -side * math.pi / 2 + random.uniform(-0.09, 0.09)
        cliff = place(mesh, x, middle, scale, turn)

        # A gap would show the hollow end of a scan against the sky, so a fallen
        # stretch sinks bit by bit instead.
        worn = 0.5 + noise.noise(Vector((middle / 45, stand, side * 9)))
        sunk = fallen * min(max(worn, 0), 1) * size.z * scale
        cliff.location.z = lift + random.uniform(-1, 1) - sunk
        ends.append(Vector((side * (stand + 1.5), y + length - 2, 0)))
        y += length * 0.86
    return ends


def rubble(random, meshes, ends):
    """Heap fallen blocks over the bare end of each cliff scan.

    A scan stops in a straight upright edge wherever its neighbour stands back.
    """
    for end in ends:
        for _ in range(16):
            out = random.random()
            turn = random.uniform(0, math.tau)
            x = end.x + 3.5 * out * math.cos(turn)
            y = end.y + 6 * out * math.sin(turn)
            tilt = (random.gauss(0, 0.3), random.gauss(0, 0.3))
            size = random.uniform(1.2, 2.8) * (1 - 0.5 * out)
            rock = place(random.choice(meshes), x, y, size, turn, 0.3, tilt)
            rock.location.z += 3.4 * (1 - out)


def mesas(short, long, tall):
    """Close the canyon with far rock. No two show the lens the same outline."""
    for mesh, x, y, scale, turn, squash in (
        (short, -60, 520, 9, 0.3, 1.0),
        (long, 60, 640, 3.4, -0.25, 1.5),
        (tall, 130, 500, 3.6, 0.45, 1.3),
        (short, -170, 580, 11, -0.7, 0.8),
        # Low broken ground in front, so the far rock rises out of something.
        (short, 10, 455, 4.2, 1.1, 0.7),
        (long, -45, 470, 1.9, 0.5, 0.9),
        (short, 75, 440, 3.4, -0.9, 0.8),
    ):
        mesa = place(mesh, x, y, scale, turn, BURIED)
        mesa.scale.z *= squash

    # The tall scan ends in an upright cut. Its mirror image meets it there, and
    # slopes back into the distance.
    turned = place(tall, 28, 514, 3.0, -0.9, BURIED)
    turned.scale = (-3.0, 3.0, 4.5)


def walls(random):
    """Two canyon walls that step back in tiers, and broken rock at their feet.

    Returns where the scans of the lowest tier on each side end.
    """
    ends = []
    scans = load("coastal_cliff_04") + load("coastal_cliff_02")
    broken = load("namaqualand_cliff_02") + load("namaqualand_cliff_01")
    for material in {slot for mesh in scans for slot in mesh.materials}:
        bare_rock(material)
    for material in {slot for mesh in scans + broken for slot in mesh.materials}:
        settle_dust(material, 0.45)
        strata(material)
        hide_back(material)

    faces = [(mesh, extent(mesh)) for mesh in scans]
    for side, tiers in TIERS.items():
        rows = [tier(random, faces, side, *row) for row in tiers]
        ends += rows[0]
        for y in range(-40, 420, 34):
            place(
                random.choice(broken),
                side * random.uniform(27, 34),
                y + random.uniform(-10, 10),
                random.uniform(0.7, 1.5),
                # Seen end on, the scans on the right show thin caps of rock.
                (math.pi / 2 if side < 0 else -0.8) + random.uniform(-0.4, 0.4),
                # The bank falls away under the front of the scan.
                BURIED + 1.1,
            )

    mesas(broken[0], scans[0], scans[-1])
    return ends


def clear_path(rocks, path, room=8.0, low=0.8):
    """Take away rocks that a banked wing could touch. Returns the rest."""
    kept = []
    for rock in rocks:
        spot = rock.location.to_2d()
        near = min((spot - point.to_2d()).length for point in path)
        if rock.dimensions.z > low and near < room:
            bpy.data.objects.remove(rock)
        else:
            kept.append(rock)
    return kept


def heap(center, reach, rings, spokes):
    """The points of one pile of sand, ring by ring from its top."""
    points = []
    for ring in range(rings + 1):
        out = ring / rings
        for spoke in range(spokes):
            turn = math.tau * spoke / spokes
            tail = 1.45 + 0.75 * max(0.0, math.sin(turn))
            radius = reach * out * tail
            x = center.x + math.cos(turn) * radius
            y = center.y + math.sin(turn) * radius

            rise = 0.17 * reach * (1 - out**2) ** 1.5
            rise *= 1 + 0.7 * noise.noise(Vector((x, y, 5)) * 1.3)
            # The far ground lies lower than `height`, and a rim above it would
            # leave a black gap.
            points.append((x, y, height(x, y) + rise - 0.5 * out**8))
    return points


def drifts(rocks, material, eye):
    """Pile sand against the rocks, longer downwind.

    Close to the lens every stone gets its lip of sand. Farther off only the
    larger ones show it.
    """
    vertices, faces = [], []
    rings, spokes = 7, 24
    for rock in rocks:
        reach = max(rock.dimensions) * 0.5
        away = (rock.location - Vector(eye)).to_2d().length
        if away > 70 or reach < (0.07 if away < 16 else 0.3):
            continue

        start = len(vertices)
        vertices += heap(rock.location, reach, rings, spokes)
        for ring in range(rings):
            for spoke in range(spokes):
                here = start + ring * spokes + spoke
                after = start + ring * spokes + (spoke + 1) % spokes
                faces.append((here, here + spokes, after + spokes, after))

    mesh = bpy.data.meshes.new("Drifts")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    mesh.shade_smooth()
    bpy.context.collection.objects.link(bpy.data.objects.new("Drifts", mesh))


def clumped(random, area):
    """Endless spots in an area, in clumps the way water and gravity leave them."""
    (west, east), (south, north) = area
    while True:
        x = random.uniform(west, east)
        y = random.uniform(south, north)
        clump = 0.5 + 0.5 * noise.noise(Vector((x / 4, y / 4, 17)))
        if random.random() <= clump**2 * 2:
            yield x, y


def strew(random, meshes, count, area, sizes, buried):
    """Cover ground with stones pressed into it, by the ten thousand.

    Each scan is copied onto the faces of a mesh, one small square per stone,
    which costs far less than an object each. `buried` is the least and the most
    of its height that a stone has underground.
    """
    spots = clumped(random, area)
    for mesh in meshes:
        tall = extent(mesh).z
        corners = []
        for _ in range(count // len(meshes)):
            x, y = next(spots)
            size = sizes[0] + (sizes[1] - sizes[0]) * random.random() ** 3
            deep = random.uniform(*buried) * tall * size
            middle = Vector((x, y, height(x, y) - deep))
            lean = Euler(
                (
                    random.gauss(0, 0.2),
                    random.gauss(0, 0.2),
                    random.uniform(0, math.tau),
                )
            )
            for across, along in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                corner = Vector((across, along, 0)) * size / 2
                corner.rotate(lean)
                corners.append(middle + corner)

        squares = bpy.data.meshes.new("Strewn")
        faces = [range(first, first + 4) for first in range(0, len(corners), 4)]
        squares.from_pydata(corners, [], faces)
        bed = bpy.data.objects.new("Strewn", squares)
        bed.instance_type = "FACES"
        bed.use_instance_faces_scale = True
        bed.show_instancer_for_render = False
        stone = bpy.data.objects.new("Strewn stone", mesh)
        stone.parent = bed
        for item in (bed, stone):
            bpy.context.collection.objects.link(item)


def scatter(random, meshes, count, area, sizes, keep_clear=None, sink=0.05):
    """Drop scans at random, one object each."""
    placed = []
    spots = clumped(random, area)
    while len(placed) < count:
        x, y = next(spots)
        if (
            keep_clear
            and (Vector((x, y)) - Vector(keep_clear[:2])).length < keep_clear[2]
        ):
            continue
        size = sizes[0] + (sizes[1] - sizes[0]) * random.random() ** 3
        tilt = (random.uniform(-0.15, 0.15), random.uniform(-0.15, 0.15))
        turn = random.uniform(0, math.tau)
        placed.append(place(random.choice(meshes), x, y, size, turn, sink, tilt))
    return placed


def foreground(boulders, shrubs, eye):
    """Crowd one side of the lens, so the shot has a near, a middle and a far."""
    x, y = eye[0], eye[1]
    near = [place(boulders[0], x + 0.75, y + 2.2, 0.34, 0.7, 0.45)]
    place(shrubs[0], x + 0.35, y + 1.7, 0.9, 0.4, 0.02)
    place(shrubs[-1], x - 1.6, y + 2.4, 0.9, 2.2, 0.02)
    return near


def lights(scene):
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.rotation_euler = SUN
    sun.data.energy = 11
    sun.data.angle = math.radians(0.6)
    # Daylight with the sun 28 degrees up, about 4900 K.
    sun.data.color = (1, 0.87, 0.73)
    bpy.context.collection.objects.link(sun)
    use_light(scene, sun, "sun")

    world = bpy.data.worlds.new("Sky")
    scene.world = world
    tree = world.node_tree
    sky = tree.nodes.new("ShaderNodeTexEnvironment")
    sky.image = bpy.data.images.load(
        str((STORE / "kloppenheim_06_puresky.hdr").resolve())
    )
    background = tree.nodes["Background"]
    background.inputs["Strength"].default_value = 0.6

    # The lamp is the sun. The clamp drops the sun already in the photograph.
    clamp = tree.nodes.new("ShaderNodeMix")
    clamp.data_type = "RGBA"
    clamp.blend_type = "DARKEN"
    factor, first, second = [socket for socket in clamp.inputs if socket.enabled]
    factor.default_value = 1
    second.default_value = (3, 3, 3, 1)
    tree.links.new(sky.outputs[0], first)
    result = next(socket for socket in clamp.outputs if socket.enabled)
    tree.links.new(result, background.inputs["Color"])
    use_light(scene, world, "sky")


def shade(random, spot, size, away):
    """Shadow the ground round `spot` with a ragged flag out of frame.

    `away` is the flag's distance toward the sun. The further it is, the softer
    its shadow.
    """
    toward_sun = Vector((0, 0, 1))
    toward_sun.rotate(SUN)
    middle = Vector(spot) + toward_sun * away
    rim = []
    for step in range(48):
        turn = math.tau * step / 48
        reach = random.uniform(0.75, 1.15)
        edge = Vector((size[0] * math.cos(turn), size[1] * math.sin(turn), 0))
        rim.append(middle + edge * reach)

    mesh = bpy.data.meshes.new("Flag")
    mesh.from_pydata(rim, [], [range(48)])
    flag = bpy.data.objects.new("Flag", mesh)
    flag.visible_camera = flag.visible_diffuse = flag.visible_glossy = False
    flag.visible_volume_scatter = False
    bpy.context.collection.objects.link(flag)


def cloud_shadows():
    """Drop broad soft shadows on parts of the canyon, so no wall is lit evenly.

    They stay off the wash, where the aircraft flies in the sun.
    """
    random = Random(23)
    for spot, size in (
        ((-46, 78, 14), (26, 24)),
        ((-40, 190, 10), (30, 46)),
        ((44, 150, 8), (24, 50)),
        ((-70, 330, 25), (70, 60)),
    ):
        shade(random, spot, size, 500)


def air():
    """Fill the canyon with thin dust so sunlight and shadow show in depth."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 260, 30))
    box = bpy.context.object
    box.name = "Air"
    box.scale = (500, 800, 90)
    material = bpy.data.materials.new("Dusty air")
    tree = material.node_tree
    tree.nodes.clear()
    volume = tree.nodes.new("ShaderNodeVolumeScatter")
    volume.inputs["Density"].default_value = 0.0013
    volume.inputs["Anisotropy"].default_value = 0.55
    volume.inputs["Color"].default_value = (1, 0.95, 0.89, 1)
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(volume.outputs[0], output.inputs["Volume"])
    box.data.materials.append(material)


def desert(scene, eye, path, flagged):
    """Build everything but the aircraft, with the finest detail round `eye`.

    `path` is the points the aircraft flies through, which stay open. `flagged`
    shades the ground at the eye.
    """
    random = Random(11)
    material = sand()
    near_ground = ((eye[0], eye[1] + 22), 56)
    dice(patch("Near ground", material, *near_ground, 0.14))
    dice(patch("Middle ground", material, (0, eye[1] + 70), 150, 0.4, hole=near_ground))
    patch("Far ground", material, (0, 260), 900, 3, 0.35)
    ends = walls(Random(2))

    # Boulder 03 stays out: it was scanned from one side, and its open back shows
    # as a black cap or a curled shell.
    boulders = [
        whole(mesh)
        for name in ("02", "05")
        for mesh in load(f"namaqualand_boulder_{name}", 0.5)
    ]
    boulders = [broken(mesh, seed) for seed in range(6) for mesh in boulders]
    for boulder in {slot for mesh in boulders for slot in mesh.materials}:
        wear(boulder, 0.07)
        bank_sand(boulder, 0.15, 0.5)
    rubble(Random(31), boulders, ends)
    fallen = talus(Random(5), boulders, eye[1] + 5, eye[1] + 150)
    shrubs = load("shrub_04", 0.3)
    close = foreground(boulders, shrubs, eye)

    clear = (eye[0], eye[1], 2.4)
    wash = ((-20, 20), (eye[1] - 2, eye[1] + 130))
    near = ((eye[0] - 9, eye[0] + 9), (eye[1] + 0.8, eye[1] + 26))
    middle = (0, eye[1] + 14, 9)
    fallen += scatter(random, boulders, 90, wash, (0.3, 1.5), middle, 0.35)
    blocks = [whole(mesh) for mesh in load("namaqualand_boulders_01", 0.5)]
    scatter(random, blocks, 60, wash, (0.6, 1.8), clear)
    rocks = [whole(mesh) for mesh in load("namaqualand_rocks_01", 0.75)]
    stones = [whole(mesh) for mesh in load("namaqualand_stones_01", 0.75)]
    for scans, low, high in ((rocks, 0.06, 0.12), (stones, 0.02, 0.05)):
        for scan in {slot for mesh in scans for slot in mesh.materials}:
            bank_sand(scan, low, high)
    close += scatter(random, rocks, 420, near, (0.3, 2.2), None, 0.07)
    drifts(clear_path(fallen, path) + close, material, eye)
    scatter(random, stones, 1300, near, (0.4, 1.6), None, 0.03)
    scatter(random, stones, 5000, near, (0.1, 0.4), None, 0.02)
    scatter(random, shrubs, 320, wash, (0.4, 1.7), clear, 0.02)
    # The scan is wet bark. Dust past one bleaches its sides as well as its top.
    twigs = load("dry_branches_medium_01", dust=1.6)
    scatter(random, twigs, 26, near, (0.5, 1.0), clear, 0.02)
    lights(scene)
    if flagged:
        shade(random, (eye[0] - 1, eye[1] + 2.5, 0), (9, 4), 30)
    cloud_shadows()
    air()

    # A lens that flies up the wash sees ground the standing one never does.
    beyond = ((-16, 16), (eye[1] + 26, eye[1] + 140))
    litter = Random(17)
    scatter(litter, rocks, 700, beyond, (0.4, 2.4), None, 0.1)
    scatter(litter, stones, 3000, beyond, (0.4, 1.8), None, 0.03)
    # Without grit between the stones, a long lens sees bare, soft sand.
    scatter(Random(23), stones, 12000, beyond, (0.15, 0.9), None, 0.02)
    floor = ((-24, 18), (eye[1] + 10, eye[1] + 100))
    strew(Random(29), stones, 45000, floor, (0.35, 1.5), (0.1, 0.5))
    strew(Random(37), rocks, 1200, floor, (0.5, 2.6), (0.35, 0.65))
    # Gravel thickens up the slopes, toward the walls it fell from.
    for slope in ((-30, -8), (8, 30)):
        scatter(litter, stones, 6000, (slope, beyond[1]), (0.3, 2), None, 0.03)
        scatter(litter, rocks, 1200, (slope, beyond[1]), (0.3, 2.6), None, 0.1)
