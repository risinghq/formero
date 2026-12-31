"""Set a subject before the lens: frame it, light it, and give it a floor."""

from math import cos, pi, radians, sin

import bpy
from mathutils import Vector
from shot.assets import STORE
from shot.passes import use_light

ASPECT = 16 / 9
SENSOR = 36


def bounds(root):
    """The corners of the box that holds every mesh below a root."""
    points = [
        item.matrix_world @ Vector(corner)
        for item in root.children_recursive
        if item.type == "MESH"
        for corner in item.bound_box
    ]
    low = Vector([min(point[axis] for point in points) for axis in range(3)])
    high = Vector([max(point[axis] for point in points) for axis in range(3)])
    return low, high


def direction(turn, rise):
    """A unit vector, `turn` degrees from -Y and `rise` degrees above level."""
    turn, rise = radians(turn), radians(rise)
    return Vector((sin(turn) * cos(rise), -cos(turn) * cos(rise), sin(rise)))


def frame_up(scene, root, lens):
    """Stand the lens where the whole subject fits, whatever its length.

    A longer lens stands further back, so the size stays and only the
    perspective changes. Returns the lens.
    """
    low, high = bounds(root)
    middle = (low + high) / 2
    out = direction(lens.turn, lens.rise)
    turn = out.to_track_quat("Z", "Y")
    half = SENSOR / 2 / lens.length

    corners = [
        turn.inverted() @ (Vector((x, y, z)) - middle)
        for x in (low.x, high.x)
        for y in (low.y, high.y)
        for z in (low.z, high.z)
    ]
    distance = max(
        max(abs(spot.x), abs(spot.y) * ASPECT) * lens.room / half + spot.z
        for spot in corners
    )

    data = bpy.data.cameras.new("Lens")
    data.lens, data.sensor_width = lens.length, SENSOR
    data.clip_start, data.clip_end = 0.05, 5000
    data.dof.use_dof = True
    data.dof.aperture_fstop = lens.stop / lens.shrink
    # Focus on the near face, where the detail is, not on the hidden middle.
    data.dof.focus_distance = distance - 0.2 * max(spot.z for spot in corners)
    eye = bpy.data.objects.new("Lens", data)
    eye.location = middle + out * distance
    eye.rotation_euler = turn.to_euler()
    scene.collection.objects.link(eye)
    scene.camera = eye
    return eye


def key_light(scene, style):
    key = style.key
    lamp = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN"))
    lamp.data.energy = key.strength
    lamp.data.angle = radians(key.width)
    lamp.data.color = key.color
    out = direction(style.lens.turn + key.turn, key.rise)
    lamp.rotation_euler = out.to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(lamp)
    use_light(scene, lamp, "sun")


def sky(scene, style):
    world = bpy.data.worlds.new("Surroundings")
    scene.world = world
    tree = world.node_tree
    background = tree.nodes["Background"]
    background.inputs["Color"].default_value = (*style.sky, 1)
    background.inputs["Strength"].default_value = style.fill
    if style.photo_sky:
        photo = tree.nodes.new("ShaderNodeTexEnvironment")
        photo.image = bpy.data.images.load(
            str((STORE / f"{style.photo_sky}.hdr").resolve())
        )
        tree.links.new(photo.outputs[0], background.inputs["Color"])
    use_light(scene, world, "sky")


def sweep(scene, root, color, room=14):
    """A table that curves up into a backdrop, so no edge shows."""
    low, high = bounds(root)
    size = max(high - low)
    middle = (low + high) / 2
    eye = scene.camera.location - middle
    away = Vector((-eye.x, -eye.y, 0)).normalized()
    across = Vector((-away.y, away.x, 0))

    bend = size * 1.6
    line = [(-size * room, 0.0), (size * 1.3, 0.0)]
    line += [
        (size * 1.3 + bend * sin(step * pi / 48), bend * (1 - cos(step * pi / 48)))
        for step in range(1, 25)
    ]
    line.append((line[-1][0], size * room))
    foot = Vector((middle.x, middle.y, low.z - 0.002))
    points = [
        foot + away * reach + Vector((0, 0, rise)) + across * side * size * room
        for reach, rise in line
        for side in (-1, 1)
    ]
    faces = [(i, i + 1, i + 3, i + 2) for i in range(0, len(points) - 2, 2)]
    mesh = bpy.data.meshes.new("Table")
    mesh.from_pydata(points, [], faces)
    mesh.shade_smooth()

    material = bpy.data.materials.new("Table")
    material.diffuse_color = (*color, 1)
    material.roughness = 0.8
    material["backdrop"] = True
    mesh.materials.append(material)
    table = bpy.data.objects.new("Table", mesh)
    scene.collection.objects.link(table)
    return table


def street_floor(scene, root, reach=120):
    """Asphalt that carries the subject's own ground out to the photograph."""
    level = root.get("ground", bounds(root)[0].z)
    bpy.ops.mesh.primitive_plane_add(size=reach, location=(0, 0, level - 0.004))
    floor = bpy.context.object
    floor.name = "Floor"
    material = bpy.data.materials.new("Floor")
    material.diffuse_color = (0.11, 0.115, 0.125, 1)
    material.roughness = 0.85
    material["scan"] = "asphalt_02"
    floor.data.materials.append(material)
    return floor
