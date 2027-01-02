"""The empty scene that a shot is built in and a frame is finished in."""

import bpy
from shot import passes
from shot.flight import FPS, FRAMES


def stage():
    """An empty scene with the frame size, frame rate and film settings."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    scene.render.fps = FPS
    scene.frame_start = 0
    scene.frame_end = FRAMES - 1
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080

    scene.render.engine = "CYCLES"
    passes.use_gpu(scene)
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.cycles.max_bounces = 6
    # Both jets are nests of clear skins, and a ray may cross all of them.
    scene.cycles.transparent_max_bounces = 32
    scene.cycles.volume_bounces = 1
    # Unbiased sampling leaves noise in thin smoke that the denoiser tears into
    # flakes. Steps twice as fine look the same, and steps twice as coarse draw
    # flames that are not there when the lens is close.
    scene.cycles.volume_biased = True
    scene.cycles.volume_step_rate = 4
    scene.cycles.volume_max_steps = 256
    scene.cycles.sample_clamp_indirect = 8
    scene.view_settings.view_transform = "AgX"
    return scene
