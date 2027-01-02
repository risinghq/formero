"""Sand and clods that a shell throws: tens of thousands of separate grains.

The smoke of a strike has no grain of its own. These fill the gap between it and
the large rocks, and draw the arcs that heavy dirt falls along.
"""

from math import cos, pi, sin
from random import Random

import bpy
from mathutils import Vector
from shot.spray import GRAVITY, age

GRAINS = 110000
JETS = 13
# Dirt leaves the crater in lumps that come apart. The rest of it is loose.
LUMPS = 420
LOOSE = 0.3
# How fast air slows a grain of sand, and a clod: the share of speed lost in a second.
SAND_DRAG, CLOD_DRAG = 3.6, 0.8


def scatter(random, spread):
    return Vector([random.gauss(0, spread) for _ in range(3)])


def launches(random, size):
    """The speed each grain leaves the crater with. Most ride in the lumps of a few jets."""
    jets = []
    for _ in range(JETS):
        turn, lean = random.uniform(0, 2 * pi), random.uniform(0.05, 1.1)
        way = Vector((sin(lean) * cos(turn), sin(lean) * sin(turn), cos(lean)))
        jets.append((way, random.uniform(14, 44), 0.04 + 0.3 * random.random() ** 2))

    def launch():
        way, fastest, spread = random.choice(jets)
        speed = fastest * random.random() ** 0.6
        return (way + scatter(random, spread)) * speed * size**0.5

    lumps = [(launch(), 0.3 + 2.2 * random.random() ** 2) for _ in range(LUMPS)]
    # A few lumps hold most of the dirt.
    shares = [random.random() ** 4 for _ in lumps]

    speeds = [launch() for _ in range(int(GRAINS * LOOSE))]
    for lump, spread in random.choices(lumps, shares, k=GRAINS - len(speeds)):
        speeds.append(lump + scatter(random, spread))
    return speeds


def flight(hit):
    """Geometry nodes that carry each grain from its launch speed to its place."""
    tree = bpy.data.node_groups.new("Grit", "GeometryNodeTree")
    for way in ("INPUT", "OUTPUT"):
        tree.interface.new_socket(
            "Geometry", in_out=way, socket_type="NodeSocketGeometry"
        )

    def clock(expression):
        node = tree.nodes.new("ShaderNodeValue")
        node.outputs[0].driver_add("default_value").driver.expression = expression
        return node.outputs[0]

    def vector(operation, first, second):
        node = tree.nodes.new("ShaderNodeVectorMath")
        node.operation = operation
        tree.links.new(first, node.inputs[0])
        if operation == "SCALE":
            tree.links.new(second, node.inputs["Scale"])
        elif isinstance(second, tuple):
            node.inputs[1].default_value = second
        else:
            tree.links.new(second, node.inputs[1])
        return node.outputs[0]

    def reckon(operation, first, second=0.0):
        node = tree.nodes.new("ShaderNodeMath")
        node.operation = operation
        for socket, value in zip(node.inputs, (first, second), strict=False):
            if isinstance(value, bpy.types.NodeSocket):
                tree.links.new(value, socket)
            else:
                socket.default_value = value
        return node.outputs[0]

    pick = tree.nodes.new("FunctionNodeRandomValue")
    heft = next(s for s in pick.outputs if s.enabled and s.type == "VALUE")

    # Neighbours that slow alike would all draw the same streak.
    drag = reckon("ADD", reckon("MULTIPLY", heft, CLOD_DRAG - SAND_DRAG), SAND_DRAG)
    old = clock(age(hit.frame))
    kept = reckon("EXPONENT", reckon("MULTIPLY", reckon("MULTIPLY", drag, old), -1.0))
    flown = reckon("DIVIDE", reckon("SUBTRACT", 1.0, kept), drag)
    late = reckon("SUBTRACT", old, flown)
    fallen = reckon("DIVIDE", reckon("MULTIPLY", late, GRAVITY), drag)

    launch = tree.nodes.new("GeometryNodeInputPosition").outputs[0]
    drop = tree.nodes.new("ShaderNodeCombineXYZ")
    tree.links.new(fallen, drop.inputs["Z"])
    spot = vector("SCALE", launch, flown)
    spot = vector("SUBTRACT", spot, drop.outputs[0])
    spot = vector("MAXIMUM", spot, (-1e4, -1e4, 0.0))

    # For each clod there are many grains of sand.
    grade = tree.nodes.new("ShaderNodeMath")
    grade.operation = "POWER"
    grade.inputs[1].default_value = 12
    tree.links.new(heft, grade.inputs[0])
    radius = tree.nodes.new("ShaderNodeMath")
    radius.operation = "MULTIPLY_ADD"
    radius.inputs[1].default_value = 0.02 * hit.size
    radius.inputs[2].default_value = 0.005 * hit.size
    tree.links.new(grade.outputs[0], radius.inputs[0])

    grains = tree.nodes.new("GeometryNodeMeshToPoints")
    start = tree.nodes.new("NodeGroupInput")
    tree.links.new(start.outputs[0], grains.inputs["Mesh"])
    tree.links.new(spot, grains.inputs["Position"])
    tree.links.new(radius.outputs[0], grains.inputs["Radius"])
    dressed = tree.nodes.new("GeometryNodeSetMaterial")
    dressed.inputs["Material"].default_value = earth()
    tree.links.new(grains.outputs[0], dressed.inputs["Geometry"])
    end = tree.nodes.new("NodeGroupOutput")
    tree.links.new(dressed.outputs[0], end.inputs[0])
    return tree


def earth():
    found = bpy.data.materials.get("Grit")
    if found:
        return found
    material = bpy.data.materials.new("Grit")
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (0.2, 0.155, 0.115, 1)
    shader.inputs["Roughness"].default_value = 1
    return material


def throw(scene, hit):
    """Throw the sand and clods of one strike."""
    mesh = bpy.data.meshes.new("Grit")
    mesh.from_pydata(launches(Random(hit.frame), hit.size), [], [])
    grains = bpy.data.objects.new("Grit", mesh)
    grains.location = hit.place
    grains.modifiers.new("Flight", "NODES").node_group = flight(hit)
    scene.collection.objects.link(grains)

    for frame, hidden in ((hit.frame - 1, True), (hit.frame, False)):
        grains.hide_render = hidden
        grains.keyframe_insert("hide_render", frame=frame)
