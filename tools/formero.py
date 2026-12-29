"""Run in Blender's text editor to select a saved Formero source."""

import json
from typing import ClassVar

import bpy
from bpy_extras.io_utils import ImportHelper


def finish(state):
    material = bpy.data.materials.new("Formero finish")
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    color = state["color"]
    channels = [int(color[start : start + 2], 16) / 255 for start in (1, 3, 5)]
    linear = [
        v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels
    ]

    material.diffuse_color = (*linear, 1)
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = state["roughness"]
    shader.inputs["Metallic"].default_value = state["metal"]
    return material


def import_form(path):
    with open(path, encoding="utf8") as source:
        data = json.load(source)

    state = data["state"]
    mesh = bpy.data.meshes.new(state["preset"])
    vertices = [(x, -z, y) for x, y, z in data["vertices"]]
    mesh.from_pydata(vertices, [], data["faces"])
    for polygon in mesh.polygons:
        polygon.use_smooth = len(polygon.vertices) == 4
    mesh.update()

    mesh.materials.append(finish(state))
    item = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.collection.objects.link(item)
    bpy.context.view_layer.objects.active = item
    item.select_set(True)
    return item


class ImportForm(bpy.types.Operator, ImportHelper):
    bl_idname = "import_scene.formero"
    bl_label = "Import Formero source"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}
    filename_ext = ".json"

    def execute(self, context):
        import_form(self.filepath)
        return {"FINISHED"}


if __name__ == "__main__":
    bpy.utils.register_class(ImportForm)
    bpy.ops.import_scene.formero("INVOKE_DEFAULT")
