"""Light and render the baked Crosswind scene in Cycles."""

import argparse
import subprocess
from math import ceil
from pathlib import Path

import bpy
from canyon import cliffs


def surface(material):
    if material.node_tree is None:
        return
    tree = material.node_tree
    shader = next((node for node in tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
    if not shader or shader.inputs["Alpha"].is_linked:
        return
    stone = material.name.startswith("Sandstone")
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.6 if stone else 7
    noise.inputs["Detail"].default_value = 7
    noise.inputs["Roughness"].default_value = 0.72
    coords = tree.nodes.new("ShaderNodeTexCoord")
    tree.links.new(coords.outputs["Object"], noise.inputs["Vector"])

    relief = tree.nodes.new("ShaderNodeBump")
    relief.inputs["Strength"].default_value = 0.52 if stone else 0.23
    relief.inputs["Distance"].default_value = 0.13 if stone else 0.012
    tree.links.new(noise.outputs["Fac"], relief.inputs["Height"])
    tree.links.new(relief.outputs["Normal"], shader.inputs["Normal"])

    if stone:
        grain = tree.nodes.new("ShaderNodeTexNoise")
        grain.inputs["Scale"].default_value = 0.21
        grain.inputs["Detail"].default_value = 8
        tree.links.new(coords.outputs["Object"], grain.inputs["Vector"])

        tone = tree.nodes.new("ShaderNodeValToRGB")
        dark, light = tone.color_ramp.elements
        dark.position = 0.27
        dark.color = (0.055, 0.025, 0.018, 1)
        light.position = 0.72
        light.color = (
            (0.44, 0.26, 0.15, 1)
            if "cliffs" in material.name
            else (0.74, 0.51, 0.31, 1)
        )
        tree.links.new(grain.outputs["Fac"], tone.inputs["Fac"])
        tree.links.new(tone.outputs["Color"], shader.inputs["Base Color"])
        return

    texture = tree.nodes.new("ShaderNodeMapRange")
    texture.inputs["To Min"].default_value = 0.2
    texture.inputs["To Max"].default_value = 0.83
    tree.links.new(noise.outputs["Fac"], texture.inputs["Value"])
    tree.links.new(texture.outputs[0], shader.inputs["Roughness"])


def atmosphere(scene):
    sun = next(obj for obj in scene.objects if obj.type == "LIGHT")
    sun.rotation_euler = (1.09, -0.34, 0.62)
    sun.data.color = (1, 0.83, 0.67)
    sun.data.angle = 0.045
    sun.data.energy = 6
    scene.world.color = (0.62, 0.78, 1.0)

    bpy.ops.object.light_add(type="AREA", location=(-26, 19, 23))
    fill = bpy.context.object
    fill.name = "Sand bounce"
    fill.data.energy = 3500
    fill.data.shape = "DISK"
    fill.data.size = 16
    fill.data.color = (1, 0.76, 0.59)
    fill.rotation_euler = (
        (scene.objects["Citadel"].location - fill.location)
        .to_track_quat("-Z", "Y")
        .to_euler()
    )

    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 80, 13))
    haze = bpy.context.object
    haze.name = "Suspended dust"
    haze.scale = (175, 430, 30)
    haze.display_type = "WIRE"
    # A clipped volume boundary leaves black rectangles against the sky.
    scene.camera.data.clip_end = max(
        scene.camera.data.clip_end, ceil(haze.scale.length * 2)
    )

    medium = bpy.data.materials.new("Valley air")
    tree = medium.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    volume = tree.nodes.new("ShaderNodeVolumeScatter")
    volume.inputs["Density"].default_value = 0.0026
    volume.inputs["Anisotropy"].default_value = 0.23
    volume.inputs["Color"].default_value = (0.95, 0.76, 0.58, 1)
    tree.links.new(volume.outputs[0], output.inputs["Volume"])
    haze.data.materials.append(medium)


def curves_for(obj):
    animation = obj.animation_data
    strip = animation.action.layers[0].strips[0]
    return strip.channelbag(animation.action_slot).fcurves


def shutter(scene):
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.42
    camera = scene.camera
    for curve in curves_for(scene.objects["Canopy"]):
        for point in curve.keyframe_points:
            point.interpolation = "CONSTANT"

    curves = curves_for(camera)
    cuts = set()
    previous = None
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        location = camera.matrix_world.translation.copy()
        if previous is not None and (location - previous).length > 6:
            cuts.update((frame - 1, frame))
            for curve in curves:
                curve.keyframe_points[frame - 1].interpolation = "CONSTANT"
            for offset in (-2, -1, 0, 1):
                scene.render.motion_blur_shutter = 0.42 if offset in (-2, 1) else 0.001
                scene.render.keyframe_insert(
                    "motion_blur_shutter", frame=frame + offset
                )
        previous = location
    return cuts


def prepare(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.volume_bounces = 2
    scene.cycles.transparent_max_bounces = 96

    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    cliffs()
    for material in bpy.data.materials:
        surface(material)
    atmosphere(scene)
    cuts = shutter(scene)
    scene.frame_set(0)
    return cuts


def encode(scene, frames, output):
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-framerate",
            str(scene.render.fps),
            "-start_number",
            str(frames.start),
            "-i",
            "dist/cinema-%03d.png",
            "-frames:v",
            str(len(frames)),
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            output,
        ],
        check=True,
    )


def render():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--impact", action="store_true")
    mode.add_argument("--film", action="store_true")
    parser.add_argument("frames", type=int, nargs="*")
    parser.add_argument("--percent", type=int, default=50)
    parser.add_argument("--samples", type=int, default=8)
    options = parser.parse_args()
    bpy.ops.wm.open_mainfile(filepath=str(Path("dist/crosswind.blend").resolve()))
    scene = bpy.context.scene
    cuts = prepare(scene)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path("dist/cinema.blend").resolve()))

    scene.render.resolution_percentage = options.percent
    scene.cycles.samples = options.samples
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    frames = options.frames
    if options.impact:
        frames = range(300, 384)
    if options.film:
        frames = range(scene.frame_start, scene.frame_end + 1)

    for frame in frames:
        scene.frame_set(frame)
        scene.render.use_motion_blur = frame not in cuts
        scene.render.filepath = str(Path(f"dist/cinema-{frame:03}.png").resolve())
        bpy.ops.render.render(write_still=True)
    if options.impact:
        encode(scene, frames, "dist/impact.mp4")
    if options.film:
        encode(scene, frames, "dist/crosswind-cycles.mp4")


if __name__ == "__main__":
    render()
