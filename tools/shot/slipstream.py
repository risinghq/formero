"""The hole and the curls that the Kestrel leaves in smoke it flies past.

A bake knows nothing of the aircraft. Here each point of a playing bake looks up
where its smoke was before the aircraft came by, so one bake serves every strike.
Close to one strike the flight is straight enough to treat as a line.
"""

from dataclasses import dataclass
from math import tau

import bpy
from mathutils import Matrix, Vector
from shot import flight, smoke, spray
from shot.passes import use_light

GRIDS = ("density_noise", "flame_noise")
# Further off than this, in metres, the air has nothing to show.
REACH = 14
# Metres, metres and seconds: the clear tunnel behind the engines.
TUNNEL = 3.4
# Two engines side by side blow a tunnel this much wider than it is tall.
FLATTEN = 1.7
TUNNEL_OPENS, TUNNEL_CLOSES = 0.06, 0.9
# Metres that the exhaust blows smoke aft, and how wide the blast is.
BLOWN, BLAST_WIDTH = 7, 3
# A wingtip's vortex: metres from the middle, strength in m2/s, its still core.
WINGTIP, SPIN, CORE = 4.2, 110, 1.3
SPIN_FADES = 0.7
# Cells of empty air round the cloud that displaced smoke may move into.
ROOM = 8


@dataclass
class Passage:
    """The aircraft going by, in the cloud's own space and units."""

    second: float
    place: Vector
    ahead: Vector
    speed: float
    wing: Vector
    unit: float


def passage(holder, item, hit):
    """Where and when the aircraft passes a strike, or None if it stays clear."""
    seconds = [frame / flight.FPS / 4 for frame in range(4 * flight.FRAMES)]
    second = min(seconds, key=lambda at: (flight.route(at) - hit.place).length)
    place = flight.route(second)
    near = (place - hit.place).to_2d().length < REACH
    if not near or second * flight.FPS < hit.frame:
        return None

    stand = Matrix.LocRotScale(holder.location, holder.rotation_euler, holder.scale)
    into = (stand @ Matrix.Translation(item.location)).inverted()
    speed = into.to_3x3() @ flight.velocity(second)
    wing = flight.attitude(second, []) @ Vector((1, 0, 0))
    return Passage(
        second,
        into @ place,
        speed.normalized(),
        speed.length,
        (into.to_3x3() @ wing).normalized(),
        1 / holder.scale.x,
    )


def vector(tree, operation, *values, result="Vector"):
    node = tree.nodes.new("ShaderNodeVectorMath")
    node.operation = operation
    for socket, value in zip(node.inputs, values, strict=False):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value
    return node.outputs[result]


def stretch(tree, direction, length):
    node = tree.nodes.new("ShaderNodeVectorMath")
    node.operation = "SCALE"
    for socket, value in ((node.inputs[0], direction), (node.inputs["Scale"], length)):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value
    return node.outputs["Vector"]


def grown(tree, age, seconds):
    """Zero when the aircraft arrives, then close to one after a few `seconds`."""
    left = smoke.scale(tree, age, -1 / seconds)
    return smoke.scale(tree, 1, smoke.scale(tree, left, 0, "EXPONENT"), "SUBTRACT")


def faded(tree, age, seconds):
    return smoke.scale(tree, smoke.scale(tree, age, -1 / seconds), 0, "EXPONENT")


def from_path(tree, place, by):
    """A point's offset from the flight line, and the seconds since it was passed."""
    offset = vector(tree, "SUBTRACT", place, by.place)
    along = vector(tree, "DOT_PRODUCT", offset, by.ahead, result="Value")
    across = vector(tree, "SUBTRACT", offset, stretch(tree, by.ahead, along))

    now = tree.nodes.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    passed = smoke.scale(tree, now, by.second, "SUBTRACT")
    age = smoke.scale(tree, passed, smoke.scale(tree, along, 1 / by.speed), "SUBTRACT")
    return across, smoke.scale(tree, age, 0, "MAXIMUM")


def noise(tree, place, size, low, high):
    """A value between about `low` and `high` that changes over `size`."""
    node = tree.nodes.new("ShaderNodeTexNoise")
    node.inputs["Scale"].default_value = 1 / size
    node.inputs["Detail"].default_value = 4
    tree.links.new(place, node.inputs["Vector"])
    spread = tree.nodes.new("ShaderNodeMapRange")
    spread.inputs["From Min"].default_value = 0.3
    spread.inputs["From Max"].default_value = 0.7
    spread.inputs["To Min"].default_value = low
    spread.inputs["To Max"].default_value = high
    tree.links.new(node.outputs[0], spread.inputs["Value"])
    return spread.outputs[0]


def bell(tree, far, width):
    """One on the flight line, falling to nothing past about twice `width`."""
    near = smoke.scale(tree, far, 1 / width)
    near = smoke.scale(tree, smoke.scale(tree, near, near), -0.5)
    return smoke.scale(tree, near, 0, "EXPONENT")


def from_engines(tree, across, by):
    """Distance from the flight line, with the wing's direction squeezed."""
    along_wing = vector(tree, "DOT_PRODUCT", across, by.wing, result="Value")
    spare = smoke.scale(tree, along_wing, 1 / FLATTEN - 1)
    squeezed = vector(tree, "ADD", across, stretch(tree, by.wing, spare))
    return vector(tree, "LENGTH", squeezed, result="Value")


def before_tunnel(tree, place, across, age, by):
    """Undo the push that the exhaust gave the air, outward and aft.

    The air keeps its volume, so smoke crowds into a rim round the tunnel. The
    exhaust then shreds that rim, or it would hang there as a neat ring.
    """
    far = from_engines(tree, across, by)
    uneven = noise(tree, place, 4 * by.unit, 0.15, 1.5)

    opened = grown(tree, age, TUNNEL_OPENS)
    width = smoke.scale(tree, opened, faded(tree, age, TUNNEL_CLOSES))
    radius = smoke.scale(tree, smoke.scale(tree, width, uneven), TUNNEL * by.unit)
    square = smoke.scale(tree, radius, radius)
    was = smoke.scale(tree, smoke.scale(tree, far, far), square, "SUBTRACT")
    was = smoke.scale(tree, smoke.scale(tree, was, 0, "MAXIMUM"), 0.5, "POWER")
    shrink = smoke.scale(tree, was, smoke.scale(tree, far, 1e-4, "MAXIMUM"), "DIVIDE")
    outward = smoke.scale(tree, shrink, 1, "SUBTRACT")
    source = vector(tree, "ADD", place, stretch(tree, across, outward))

    blast = bell(tree, far, BLAST_WIDTH * by.unit)
    blown = smoke.scale(tree, blast, grown(tree, age, 0.3))
    blown = smoke.scale(tree, smoke.scale(tree, blown, uneven), BLOWN * by.unit)
    source = vector(tree, "ADD", source, stretch(tree, by.ahead, blown))

    holes = noise(tree, place, 1.6 * by.unit, -0.6, 1.6)
    shred = smoke.scale(tree, bell(tree, far, 1.3 * TUNNEL * by.unit), opened)
    left = smoke.scale(tree, 1, smoke.scale(tree, shred, holes), "SUBTRACT")
    left = smoke.scale(tree, smoke.scale(tree, left, 0, "MAXIMUM"), 1, "MINIMUM")
    clear = smoke.ramp(tree, was, 0, 0.5 * by.unit)
    return source, smoke.scale(tree, clear, left)


def before_vortex(tree, place, age, by, side):
    """Undo the turn that one wingtip's vortex gave the air."""
    center = by.place + by.wing * side * WINGTIP * by.unit
    offset = vector(tree, "SUBTRACT", place, center)
    along = vector(tree, "DOT_PRODUCT", offset, by.ahead, result="Value")
    arm = vector(tree, "SUBTRACT", offset, stretch(tree, by.ahead, along))

    far = vector(tree, "LENGTH", arm, result="Value")
    square = smoke.scale(
        tree, smoke.scale(tree, far, far), (CORE * by.unit) ** 2, "ADD"
    )
    turned = smoke.scale(tree, grown(tree, age, SPIN_FADES), SPIN * SPIN_FADES / tau)
    angle = smoke.scale(tree, smoke.scale(tree, turned, by.unit**2), square, "DIVIDE")

    # Both vortices push the air between the wings down.
    down = by.ahead.cross(by.wing)
    way = 1 if down.z > 0 else -1
    turn = tree.nodes.new("ShaderNodeVectorRotate")
    turn.rotation_type = "AXIS_ANGLE"
    turn.inputs["Center"].default_value = center
    turn.inputs["Axis"].default_value = by.ahead
    tree.links.new(place, turn.inputs["Vector"])
    tree.links.new(smoke.scale(tree, angle, side * way), turn.inputs["Angle"])
    return turn.outputs[0]


def rebuild(tree, by):
    """Write every grid again, each point filled with the smoke that moved there."""
    source = tree.nodes.new("NodeGroupInput").outputs[0]
    place = tree.nodes.new("GeometryNodeInputPosition").outputs[0]
    across, age = from_path(tree, place, by)
    was, clear = before_tunnel(tree, place, across, age, by)
    for side in (-1, 1):
        was = before_vortex(tree, was, age, by, side)

    grids = {}
    for name in GRIDS:
        get = tree.nodes.new("GeometryNodeGetNamedGrid")
        get.inputs["Name"].default_value = name
        tree.links.new(source, get.inputs["Volume"])
        grids[name] = get.outputs["Grid"]

    room = tree.nodes.new("GeometryNodeGridDilateAndErode")
    room.inputs["Steps"].default_value = ROOM
    tree.links.new(grids[GRIDS[0]], room.inputs["Grid"])

    fill = tree.nodes.new("GeometryNodeFieldToGrid")
    fill.grid_items.clear()
    tree.links.new(room.outputs[0], fill.inputs["Topology"])
    volume = source
    for name, grid in grids.items():
        fill.grid_items.new("FLOAT", name)
        look = tree.nodes.new("GeometryNodeSampleGrid")
        tree.links.new(grid, look.inputs["Grid"])
        tree.links.new(was, look.inputs["Position"])
        tree.links.new(smoke.scale(tree, look.outputs[0], clear), fill.inputs[name])

        store = tree.nodes.new("GeometryNodeStoreNamedGrid")
        store.inputs["Name"].default_value = name
        tree.links.new(volume, store.inputs["Volume"])
        tree.links.new(fill.outputs[name], store.inputs["Grid"])
        volume = store.outputs[0]

    tree.links.new(volume, tree.nodes.new("NodeGroupOutput").inputs[0])


def cut(scene, holder, hit, length):
    """Let the aircraft tear the cloud in `holder` if it passes the strike.

    The torn cloud goes through `spray.bake`, like the thrown dirt: the baked one
    turns into its hidden maker, and a twin in the same place shows the result.
    """
    maker = holder.children[0]
    by = passage(holder, maker, hit)
    if by is None:
        return

    tree = bpy.data.node_groups.new("Slipstream", "GeometryNodeTree")
    for way in ("INPUT", "OUTPUT"):
        tree.interface.new_socket(
            "Volume", in_out=way, socket_type="NodeSocketGeometry"
        )
    rebuild(tree, by)
    maker.modifiers.new("Slipstream", "NODES").node_group = tree

    torn = bpy.data.objects.new("Torn burst", bpy.data.volumes.new("Torn burst"))
    torn.data.materials.append(maker.data.materials[0])
    torn.parent, torn.location = holder, maker.location
    use_light(scene, torn, "fire")
    scene.collection.objects.link(torn)
    spray.hide_maker(maker, torn, hit.frame, length)
