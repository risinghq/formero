"""Simulated smoke: the emitters and the air that make it, and its material.

An effect bakes its simulation to VDB files once. `cloud` plays those files in a
shot.
"""

import bpy
from shot.passes import use_light
from shot.world import blend


def ragged(flow):
    """Break the source into clumps, so what it pours has no smooth skin."""
    clumps = bpy.data.textures.get("Clumps") or bpy.data.textures.new(
        "Clumps", "CLOUDS"
    )
    clumps.noise_scale = 0.45
    clumps.contrast = 2.2
    flow.use_texture = True
    flow.noise_texture = clumps
    flow.texture_size = 1


def emitter(name, radius, place, **settings):
    """A ball that pours smoke into the simulation."""
    bpy.ops.mesh.primitive_ico_sphere_add(radius=radius, subdivisions=3, location=place)
    ball = bpy.context.object
    ball.name = name
    ball.hide_render = True

    ball.modifiers.new("Fluid", "FLUID").fluid_type = "FLOW"
    flow = ball.modifiers[0].flow_settings
    flow.flow_type, flow.flow_behavior = "SMOKE", "INFLOW"
    flow.surface_distance = 0.3
    flow.subframes = 3
    ragged(flow)
    for setting, value in settings.items():
        setattr(flow, setting, value)
    return ball


def domain(size, voxel, length, folder):
    """The box of air that a simulation fills, standing on the ground."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, size.z / 2 - 0.4))
    box = bpy.context.object
    box.scale = size
    box.modifiers.new("Fluid", "FLUID").fluid_type = "DOMAIN"

    air = box.modifiers[0].domain_settings
    air.domain_type = "GAS"
    air.resolution_max = round(max(size) / voxel)
    # An adaptive box writes a wrong voxel size, which stretches the early frames.
    air.use_adaptive_domain = False
    air.use_noise = True
    air.noise_scale = 2
    air.cache_type = "ALL"
    air.cache_data_format = air.cache_noise_format = "OPENVDB"
    air.cache_directory = str(folder.resolve())
    air.cache_frame_start, air.cache_frame_end = 1, length
    return box, air


def bake(box):
    with bpy.context.temp_override(object=box, active_object=box):
        bpy.ops.fluid.bake_all()


def grid(tree, name):
    node = tree.nodes.new("ShaderNodeAttribute")
    node.attribute_name = name
    return node.outputs["Fac"]


def scale(tree, first, second, operation="MULTIPLY"):
    node = tree.nodes.new("ShaderNodeMath")
    node.operation = operation
    for socket, value in zip(node.inputs, (first, second), strict=False):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value
    return node.outputs[0]


def ramp(tree, value, start, end):
    """Zero below `start`, one above `end`, smooth between."""
    node = tree.nodes.new("ShaderNodeMapRange")
    node.interpolation_type = "SMOOTHSTEP"
    node.inputs["From Min"].default_value = start
    node.inputs["From Max"].default_value = end
    tree.links.new(value, node.inputs["Value"])
    return node.outputs[0]


def clumps(tree, size, start, end):
    """Detail finer than the simulation, as one in a clump and zero between.

    It is laid in the world's metres, so a flattened cloud keeps round clumps.
    """
    place = tree.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1 / size
    noise.inputs["Detail"].default_value = 5
    tree.links.new(place, noise.inputs["Vector"])
    return ramp(tree, noise.outputs[0], start, end)


def inside(tree, box, margin=5, ragged=7):
    """One in the middle of a simulation, falling to zero in a ragged dome.

    Late in an effect the dust fills its box. A fade along the four sides would
    show the box. The dome is as wide as the shorter side and runs the length of
    the longer one.
    """
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    place = tree.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    tree.links.new(place, split.inputs[0])

    radius = min(box.x, box.y) / 2
    # Dust thins with height, so the dome is taller than it is wide.
    lift = scale(tree, split.outputs["Z"], 0.7)
    square = scale(tree, lift, lift)
    for axis, length in zip("XY", box, strict=False):
        off = scale(tree, split.outputs[axis], length / 2, "SUBTRACT")
        off = scale(tree, off, 0, "ABSOLUTE")
        off = scale(tree, off, length / 2 - radius, "SUBTRACT")
        off = scale(tree, off, 0, "MAXIMUM")
        square = scale(tree, square, scale(tree, off, off), "ADD")

    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.2
    noise.inputs["Detail"].default_value = 3
    tree.links.new(place, noise.inputs["Vector"])
    bite = scale(tree, noise.outputs[0], ragged)

    reach = scale(tree, square, 0.5, "POWER")
    gap = scale(tree, radius, scale(tree, reach, bite, "ADD"), "SUBTRACT")
    return ramp(tree, gap, 0, margin)


def dust(name, color, thickness, box, torn):
    """Dust of one colour, played from a simulation the size of `box`.

    `torn` is the size in metres of the clumps that thin dust breaks into.
    """
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    tree.nodes.clear()
    volume = tree.nodes.new("ShaderNodeVolumePrincipled")
    volume.inputs["Density Attribute"].default_value = ""
    volume.inputs["Anisotropy"].default_value = 0.35
    volume.inputs["Emission Strength"].default_value = 0

    density = grid(tree, "density_noise")
    # The solver leaves a soft haze round each billow. Cutting it gives an edge.
    solid = scale(tree, density, ramp(tree, density, 0, 0.01))
    solid = scale(tree, solid, inside(tree, box))
    solid = scale(tree, solid, clumps(tree, torn, 0.36, 0.62))
    tree.links.new(scale(tree, solid, thickness), volume.inputs["Density"])

    # Few bounces are traced, so the dust is paler than the ground it came from.
    # The thick of it carries wet earth and soot.
    dark = tuple(channel * 0.3 for channel in color[:3]) + (1,)
    tone = blend(tree, ramp(tree, density, 0.35, 1.5), color, dark)
    tree.links.new(tone, volume.inputs["Color"])

    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(volume.outputs[0], output.inputs["Volume"])
    return material


def cloud(name, folder, material, size, first, length, skip=0):
    """Play a baked simulation from frame `first`, standing on its origin.

    The first `skip` frames of the bake are left out.
    """
    volume = bpy.data.volumes.new(name)
    volume.filepath = str((folder / "noise" / "fluid_noise_0001.vdb").resolve())
    volume.is_sequence = True
    volume.sequence_mode = "CLIP"
    volume.frame_start, volume.frame_duration = first, length - skip
    volume.frame_offset = skip
    volume.materials.append(material)

    holder = bpy.data.objects.new(name, None)
    item = bpy.data.objects.new(f"{name} volume", volume)
    item.parent = holder
    # Where clouds overlap, Cycles credits their flames to the cloud that a ray
    # entered first. One outside this light would cut black blocks out of the fire.
    use_light(bpy.context.scene, item, "fire")
    # A simulation counts from the corner of its box.
    item.location = (-size.x / 2, -size.y / 2, -0.4)
    for each in (holder, item):
        bpy.context.scene.collection.objects.link(each)
    return holder
