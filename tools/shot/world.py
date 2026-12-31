"""Build the desert canyon from scanned rock, at the size the scans were taken.

The aircraft flies along Y through a wash at X = 0. Distances are in metres.
"""

import math
from random import Random

import bpy
from mathutils import Euler, Vector, noise
from shot.assets import STORE
from shot.passes import use_light

SUN = Euler((math.radians(62), 0, math.radians(112)))
DUST = (0.4, 0.25, 0.16, 1)

# The scans come from grey granite. This stain turns them to iron-red sandstone.
RUST = (1, 0.66, 0.44, 1)

# The cliff scans are open shells with a ragged lower rim. This share of a metre
# per unit of scale puts the rim underground.
BURIED = 1.9

# Each tier of the canyon: where its face stands, how high its foot is above the
# ground, how large its scans are, and the share of its length that has fallen.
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


def height(x, y):
    """Ground level: a flat wash that rises into rough banks."""
    bank = max(0.0, abs(x - 5 * math.sin(y / 38)) - 9)
    rise = 7 * (1 - math.exp(-((bank / 26) ** 2)))
    drift = 0.5 * noise.noise(Vector((x / 14, y / 19, 3)))
    ripple = 0.09 * noise.noise(Vector((x / 1.7, y / 2.3, 8)))
    return rise + drift + ripple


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


def patches(tree, coords, size):
    node = tree.nodes.new("ShaderNodeTexNoise")
    node.inputs["Scale"].default_value = 1 / size
    node.inputs["Detail"].default_value = 6
    tree.links.new(coords, node.inputs["Vector"])
    ramp = tree.nodes.new("ShaderNodeMapRange")
    ramp.interpolation_type = "SMOOTHSTEP"
    ramp.inputs["From Min"].default_value = 0.42
    ramp.inputs["From Max"].default_value = 0.58
    tree.links.new(node.outputs[0], ramp.inputs["Value"])
    return ramp.outputs[0]


def sand():
    """Mix two scans laid at unrelated sizes, so neither repeats visibly."""
    material = bpy.data.materials.new("Wash")
    tree = material.node_tree
    shader = tree.nodes["Principled BSDF"]
    coords = tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    fine = scaled(tree, coords, 2.48, 0.0)
    broad = scaled(tree, coords, 5.3, 0.9)
    mask = patches(tree, coords, 3.5)

    color = blend(
        tree,
        mask,
        texture(tree, "gravelly_sand", "diffuse", fine),
        texture(tree, "rocky_trail_02", "diffuse", broad),
    )
    tone = blend(
        tree, patches(tree, coords, 21), (1.0, 0.84, 0.68, 1), (0.8, 0.61, 0.47, 1)
    )
    tree.links.new(blend(tree, 1, color, tone, "MULTIPLY"), shader.inputs["Base Color"])

    rough = blend(
        tree,
        mask,
        texture(tree, "gravelly_sand", "rough", fine),
        texture(tree, "rocky_trail_02", "rough", broad),
    )
    tree.links.new(rough, shader.inputs["Roughness"])

    relief = blend(
        tree,
        mask,
        texture(tree, "gravelly_sand", "height", fine),
        texture(tree, "rocky_trail_02", "height", broad),
    )
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.07
    tree.links.new(relief, bump.inputs["Height"])
    tree.links.new(bump.outputs[0], shader.inputs["Normal"])
    return material


def patch(name, material, center, size, step, drop=0.0):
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
            faces.append((corner, corner + 1, corner + count + 2, corner + count + 1))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    mesh.shade_smooth()
    ground = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ground)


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
    tones.color_ramp.elements[0].color = (0.5, 0.36, 0.3, 1)
    tones.color_ramp.elements[1].position = 0.66
    tones.color_ramp.elements[1].color = (1, 0.94, 0.86, 1)
    middle = tones.color_ramp.elements.new(0.5)
    middle.color = (0.82, 0.6, 0.48, 1)
    tree.links.new(layers.outputs[0], tones.inputs["Fac"])
    color = shader.inputs["Base Color"]
    tree.links.new(
        blend(tree, 1, color.links[0].from_socket, tones.outputs[0], "MULTIPLY"), color
    )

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

    scan = blend(tree, 1, socket.links[0].from_socket, RUST, "MULTIPLY")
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


def place(mesh, x, y, scale, turn, sink=0.12, tilt=(0, 0)):
    """Stand a scan on the ground, sunk a little so no edge floats."""
    item = bpy.data.objects.new(mesh.name, mesh)
    item.scale = (scale, scale, scale)
    item.rotation_euler = (tilt[0], tilt[1], turn)
    item.location = (x, y, height(x, y) - sink * scale)
    bpy.context.collection.objects.link(item)
    return item


def talus(random, meshes, near, far):
    """Fallen rock along the foot of both walls, largest where it stopped first."""
    fallen = []
    for side in (-1, 1):
        for _ in range(170):
            fall = random.random()
            x = side * (31 - 9 * fall)
            size = random.uniform(0.6, 1) * (2.6 - 1.9 * fall)
            tilt = (random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3))
            turn = random.uniform(0, math.tau)
            mesh = random.choice(meshes)
            y = random.uniform(near, far)
            fallen.append(place(mesh, x, y, size, turn, 0.3, tilt))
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

    `faces` pairs each scan with its extent. Neighbours overlap, so their open
    ends stay hidden inside each other.
    """
    y = CANYON[0] + random.uniform(-30, 0)
    while y < CANYON[1]:
        mesh, size = random.choice(faces)
        scale = random.uniform(*sizes)
        length, depth = size.x * scale, size.y * scale
        if random.random() >= fallen:
            x = side * (stand + depth / 2 + random.uniform(-3, 3))
            middle = y + length / 2
            turn = -side * math.pi / 2 + random.uniform(-0.09, 0.09)
            cliff = place(mesh, x, middle, scale, turn)
            cliff.location.z = lift + random.uniform(-1, 1)
        y += length * 0.86


def mesas(short, long, tall):
    """Close the canyon with far rock. No two show the lens the same outline."""
    for mesh, x, y, scale, turn, squash in (
        (short, -60, 520, 9, 0.3, 1.0),
        (long, 60, 640, 3.4, -0.25, 1.5),
        (tall, 130, 500, 3.6, 0.45, 1.3),
        (short, -170, 580, 11, -0.7, 0.8),
    ):
        mesa = place(mesh, x, y, scale, turn, BURIED)
        mesa.scale.z *= squash


def walls(random):
    """Two canyon walls that step back in tiers, and broken rock at their feet."""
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
        for stand, lift, sizes, fallen in tiers:
            tier(random, faces, side, stand, lift, sizes, fallen)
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
    """Pile sand against the larger rocks near the lens, longer downwind."""
    vertices, faces = [], []
    rings, spokes = 7, 24
    for rock in rocks:
        reach = max(rock.dimensions) * 0.5
        if reach < 0.3 or (rock.location - Vector(eye)).to_2d().length > 70:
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


def scatter(random, meshes, count, area, sizes, keep_clear=None, sink=0.05):
    """Drop scans at random, in clumps the way water and gravity leave them."""
    (west, east), (south, north) = area
    placed = []
    while len(placed) < count:
        x = random.uniform(west, east)
        y = random.uniform(south, north)
        clump = 0.5 + 0.5 * noise.noise(Vector((x / 4, y / 4, 17)))
        if random.random() > clump**2 * 2:
            continue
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
    place(boulders[0], x + 0.75, y + 2.2, 0.34, 0.7, 0.1)
    place(boulders[-1], x + 0.1, y + 4.2, 0.4, 2.1, 0.1)
    place(shrubs[0], x + 0.35, y + 1.7, 0.9, 0.4, 0.02)
    place(shrubs[-1], x - 1.6, y + 2.4, 0.9, 2.2, 0.02)


def lights(scene):
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.rotation_euler = SUN
    sun.data.energy = 11
    sun.data.angle = math.radians(0.6)
    sun.data.color = (1, 0.78, 0.56)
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


def shade(random, eye):
    """Shadow the ground at the lens with a ragged flag out of frame."""
    toward_sun = Vector((0, 0, 1))
    toward_sun.rotate(SUN)
    middle = Vector((eye[0] - 1, eye[1] + 2.5, 0)) + toward_sun * 30
    rim = []
    for step in range(48):
        turn = math.tau * step / 48
        reach = random.uniform(0.75, 1.15)
        rim.append(middle + Vector((9 * math.cos(turn), 4 * math.sin(turn), 0)) * reach)

    mesh = bpy.data.meshes.new("Flag")
    mesh.from_pydata(rim, [], [range(48)])
    flag = bpy.data.objects.new("Flag", mesh)
    flag.visible_camera = flag.visible_diffuse = flag.visible_glossy = False
    bpy.context.collection.objects.link(flag)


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
    volume.inputs["Color"].default_value = (1, 0.86, 0.74, 1)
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
    patch("Near ground", material, (eye[0], eye[1] + 22), 56, 0.14)
    patch("Far ground", material, (0, 260), 900, 3, 0.35)
    walls(Random(2))

    boulders = [
        mesh
        for name in ("02", "03", "05")
        for mesh in load(f"namaqualand_boulder_{name}", 0.5)
    ]
    for boulder in {slot for mesh in boulders for slot in mesh.materials}:
        bank_sand(boulder, 0.15, 0.5)
    fallen = talus(Random(5), boulders, eye[1] + 5, eye[1] + 150)
    shrubs = load("shrub_04", 0.3)
    foreground(boulders, shrubs, eye)

    clear = (eye[0], eye[1], 2.4)
    wash = ((-20, 20), (eye[1] - 2, eye[1] + 130))
    near = ((eye[0] - 9, eye[0] + 9), (eye[1] + 0.8, eye[1] + 26))
    middle = (0, eye[1] + 14, 9)
    fallen += scatter(random, boulders, 90, wash, (0.3, 1.5), middle, 0.2)
    drifts(clear_path(fallen, path), material, eye)
    scatter(random, load("namaqualand_boulders_01", 0.5), 60, wash, (0.6, 1.8), clear)
    rocks = load("namaqualand_rocks_01", 0.75)
    stones = load("namaqualand_stones_01", 0.75)
    scatter(random, rocks, 420, near, (0.3, 2.2), None, 0.1)
    scatter(random, stones, 1300, near, (0.4, 1.6), None, 0.03)
    scatter(random, stones, 5000, near, (0.1, 0.4), None, 0.02)
    scatter(random, shrubs, 130, wash, (0.6, 1.6), clear, 0.02)
    # The scan is wet bark. Dust past one bleaches its sides as well as its top.
    twigs = load("dry_branches_medium_01", dust=1.6)
    scatter(random, twigs, 26, near, (0.5, 1.0), clear, 0.02)
    lights(scene)
    if flagged:
        shade(random, eye)
    air()

    # A lens that flies up the wash sees ground the standing one never does.
    beyond = ((-16, 16), (eye[1] + 26, eye[1] + 140))
    litter = Random(17)
    scatter(litter, rocks, 700, beyond, (0.4, 2.4), None, 0.1)
    scatter(litter, stones, 3000, beyond, (0.4, 1.8), None, 0.03)
