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


def settle_dust(material, amount):
    """Lay the wash's own dust on faces that look up, thinly on the rest."""
    tree = material.node_tree
    shader = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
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
    for side in (-1, 1):
        for _ in range(170):
            fall = random.random()
            x = side * (31 - 9 * fall)
            size = random.uniform(0.6, 1) * (2.6 - 1.9 * fall)
            tilt = (random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3))
            turn = random.uniform(0, math.tau)
            mesh = random.choice(meshes)
            place(mesh, x, random.uniform(near, far), size, turn, 0.3, tilt)


def walls(random):
    cliffs = load("namaqualand_cliff_02", 0.45) + load("namaqualand_cliff_01", 0.45)
    long, short = cliffs[0], cliffs[-1]
    for side in (-1, 1):
        facing = -side * math.pi / 2
        for y in range(-40, 420, 24):
            x = side * random.uniform(33, 41)
            scale = random.uniform(1.7, 2.7)
            place(long, x, y, scale, facing + random.uniform(-0.3, 0.3), BURIED)
            place(
                long,
                side * random.uniform(62, 80),
                y + 9,
                random.uniform(3.4, 5.4),
                facing + random.uniform(-0.4, 0.4),
                1.0,
            )
            if random.random() < 0.6:
                place(
                    short,
                    side * random.uniform(20, 28),
                    y + 6,
                    random.uniform(0.6, 1.2),
                    facing + random.uniform(-0.4, 0.4),
                    BURIED,
                )
    for x, y, scale in ((-60, 520, 9), (40, 600, 11), (120, 500, 8), (-150, 560, 10)):
        place(long, x, y, scale, math.pi + random.uniform(-0.4, 0.4), BURIED)


def scatter(random, meshes, count, area, sizes, keep_clear=None, sink=0.05):
    """Drop scans at random, in clumps the way water and gravity leave them."""
    (west, east), (south, north) = area
    placed = 0
    while placed < count:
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
        place(
            random.choice(meshes), x, y, size, random.uniform(0, math.tau), sink, tilt
        )
        placed += 1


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


def desert(scene, eye):
    """Build everything the camera at `eye` sees except the aircraft."""
    random = Random(11)
    material = sand()
    patch("Near ground", material, (eye[0], eye[1] + 22), 56, 0.14)
    patch("Far ground", material, (0, 260), 900, 3, 0.35)
    walls(random)

    boulders = [
        mesh
        for name in ("02", "03", "05")
        for mesh in load(f"namaqualand_boulder_{name}", 0.5)
    ]
    talus(Random(5), boulders, eye[1] + 5, eye[1] + 150)
    shrubs = load("shrub_04", 0.3)
    foreground(boulders, shrubs, eye)

    clear = (eye[0], eye[1], 2.4)
    wash = ((-20, 20), (eye[1] - 2, eye[1] + 130))
    near = ((eye[0] - 9, eye[0] + 9), (eye[1] + 0.8, eye[1] + 26))
    scatter(random, boulders, 90, wash, (0.3, 1.5), (0, eye[1] + 14, 9), 0.2)
    scatter(random, load("namaqualand_boulders_01", 0.5), 60, wash, (0.6, 1.8), clear)
    rocks = load("namaqualand_rocks_01", 0.75)
    stones = load("namaqualand_stones_01", 0.75)
    scatter(random, rocks, 420, near, (0.3, 2.2), None, 0.1)
    scatter(random, stones, 1300, near, (0.4, 1.6), None, 0.03)
    scatter(random, stones, 5000, near, (0.1, 0.4), None, 0.02)
    scatter(random, shrubs, 130, wash, (0.6, 1.6), clear, 0.02)
    scatter(random, load("dry_branches_medium_01"), 26, near, (0.5, 1.0), clear, 0.02)
    lights(scene)
    shade(random, eye)
    air()
