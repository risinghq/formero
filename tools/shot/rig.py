"""Turn an aircraft's joints into an armature with a few named controls.

A part declares how it moves when it makes its joint. A bone lies along its
hinge or its slide, so it always turns about, or moves along, its own length.
"""

import bpy
from mathutils import Matrix, Vector

HINGE = 0.3
CONTROLS = {
    "gear": (0.0, 0, 1, "Landing gear: 0 is stowed, 1 is down and locked"),
    "compress": (0.0, 0, 1, "Weight on the wheels"),
    "steer": (0.0, -1, 1, "Nose wheel"),
    "roll": (0.0, -1e4, 1e4, "Wheel turns"),
    "flaps": (0.0, 0, 1, "Flaps: 1 is full landing setting"),
    "sweep": (0.0, 0, 1, "Wings: 1 is fully swept"),
    "canopy": (0.0, 0, 1, "Canopy: 1 is open"),
    "spin": (0.0, -1e4, 1e4, "Fan turns"),
    "throttle": (0.3, 0, 1, "Thrust: opens the nozzles and lights the burners"),
    "yaw": (0.0, -1, 1, "Nose toward +X: fins, nozzles and one engine harder"),
    "pitch": (0.0, 0, 1, "Pull: the nozzles tip up"),
    "bank": (0.0, -1, 1, "Roll toward +X: the flaps move against each other"),
}


def joint(name, at, parent=None, axis=(0, HINGE, 0), turn="", slide="", reach=""):
    """A pivot, `at` metres from the craft's own origin.

    `turn` (degrees) and `slide` (metres) are expressions of the controls.
    `reach` names the joint that the end of this bone must follow.
    """
    pivot = bpy.data.objects.new(name, None)
    pivot.empty_display_size = HINGE
    pivot["at"] = [float(value) for value in at]
    pivot["axis"] = [float(value) for value in axis]
    pivot["turn"], pivot["slide"], pivot["reach"] = turn, slide, reach
    if parent:
        pivot.parent = parent
        pivot.location = Vector(at) - Vector(parent["at"])
    bpy.context.scene.collection.objects.link(pivot)
    return pivot


def linkage(name, points, base, target):
    """Two rods and an elbow that keep `base` and `target` connected."""
    start, elbow, end = (Vector(point) for point in points)
    grip = joint(f"{name} grip", end, target)
    upper = joint(f"{name} upper", start, base, elbow - start)
    lower = joint(f"{name} lower", elbow, upper, end - elbow, reach=grip.name)
    return upper, lower


def drive(owner, path, index, armature, expression):
    """Compute one value from the controls that the expression names."""
    curve = owner.driver_add(path, index) if index >= 0 else owner.driver_add(path)
    driver = curve.driver
    driver.type = "SCRIPTED"
    for control in CONTROLS:
        if control not in expression:
            continue
        variable = driver.variables.new()
        variable.name = control
        variable.targets[0].id = armature
        variable.targets[0].data_path = f'pose.bones["Controls"]["{control}"]'
    driver.expression = expression


def add_bones(armature, joints):
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    bones = armature.data.edit_bones
    controls = bones.new("Controls")
    controls.head, controls.tail = (0, 0, 2.2), (0, 0.6, 2.2)

    for item in joints:
        bone = bones.new(item.name)
        bone.head = Vector(item["at"])
        bone.tail = bone.head + Vector(item["axis"])
        # Rods bend about the craft's X, so their own X must lie along it.
        if abs(bone.vector.x) < 1e-6:
            bone.align_roll(Vector((1, 0, 0)).cross(bone.vector))
        if item.parent and item.parent.name in bones:
            bone.parent = bones[item.parent.name]
    bpy.ops.object.mode_set(mode="OBJECT")


def add_controls(armature):
    owner = armature.pose.bones["Controls"]
    for name, (value, low, high, about) in CONTROLS.items():
        owner[name] = value
        owner.id_properties_ui(name).update(
            min=low, max=high, soft_min=low, soft_max=high, description=about
        )
    return owner


def add_motion(armature, item):
    bone = armature.pose.bones[item.name]
    bone.rotation_mode = "XYZ"
    if item["turn"]:
        drive(bone, "rotation_euler", 1, armature, f"radians({item['turn']})")
    if item["slide"]:
        drive(bone, "location", 1, armature, item["slide"])
    if not item["reach"]:
        return

    for link in (bone, bone.parent):
        link.lock_ik_y = link.lock_ik_z = True
    follow = bone.constraints.new("IK")
    follow.target = armature
    follow.subtarget = item["reach"]
    follow.chain_count = 2


def hang(armature, item):
    """Move a joint's meshes and lights to its bone, in the same place."""
    bone = armature.data.bones[item.name]
    tip = bone.matrix_local @ Matrix.Translation((0, bone.length, 0))
    for part in [child for child in item.children if child.type in ("MESH", "LIGHT")]:
        part.parent = armature
        part.parent_type = "BONE"
        part.parent_bone = item.name
        part.matrix_parent_inverse = tip.inverted()
        part.location += Vector(item["at"])


def rig(root):
    """Replace the joints below `root` with bones. Returns the controls."""
    joints = [item for item in root.children_recursive if "at" in item]
    armature = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
    armature.parent = root
    armature.show_in_front = True
    bpy.context.scene.collection.objects.link(armature)

    add_bones(armature, joints)
    controls = add_controls(armature)
    for item in joints:
        add_motion(armature, item)
        hang(armature, item)
    for item in joints:
        bpy.data.objects.remove(item)
    return controls
