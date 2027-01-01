"""Render a frame as a multilayer EXR that keeps each light and mask apart."""

import bpy

LIGHTS = ("sun", "sky", "bounce", "engine", "burner", "fire", "flash")


def use_light(scene, owner, name):
    layer = scene.view_layers[0]
    if name not in layer.lightgroups:
        layer.lightgroups.add(name=name)
    owner.lightgroup = name


def use_gpu(scene):
    """Render on the graphics card of a machine that has one Cycles can use."""
    cycles = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        cards = [
            card for card in cycles.get_devices_for_type(kind) if card.type == kind
        ]
        if not cards:
            continue
        cycles.compute_device_type = kind
        for card in cards:
            card.use = True
        scene.cycles.device = "GPU"
        print("RENDERING ON", kind, cards[0].name)
        return


def enable_passes(scene, near, far):
    layer = scene.view_layers[0]
    layer.use_pass_combined = True
    layer.use_pass_z = True
    layer.use_pass_mist = True
    layer.use_pass_cryptomatte_asset = True
    layer.cycles.denoising_store_passes = True

    # Mist averages over lens and shutter samples. Depth keeps one sample a
    # pixel, so fog built on it cuts a hard edge around a blurred object.
    mist = scene.world.mist_settings
    mist.start = near
    mist.depth = far - near
    mist.falloff = "LINEAR"


def enable_drawing(scene):
    """Keep colour, light and shape apart, for the layers that draw by hand."""
    layer = scene.view_layers[0]
    for name in ("normal", "diffuse_color", "diffuse_direct", "emit"):
        setattr(layer, f"use_pass_{name}", True)


def write_passes(scene, frame, path, samples):
    scene.frame_set(frame)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.render.use_compositing = False

    settings = scene.render.image_settings
    settings.media_type = "MULTI_LAYER_IMAGE"
    settings.file_format = "OPEN_EXR_MULTILAYER"
    settings.color_depth = "16"
    settings.exr_codec = "DWAA"

    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
