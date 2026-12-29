"""Run after bun run build with bpy and Playwright installed."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


def exercise(page, folder):
    page.set_default_timeout(90000)
    page.on("pageerror", lambda error: print(error))
    page.goto(Path("dist/index.html").resolve().as_uri())
    page.locator("circle").first.wait_for()
    page.screenshot(path="dist/preview.png")
    point = page.locator("circle").nth(4).bounding_box()
    page.mouse.move(point["x"] + 3, point["y"] + 3)
    page.mouse.down()
    page.mouse.move(point["x"] + 38, point["y"] + 3)
    page.mouse.up()
    assert page.locator("circle").nth(4).get_attribute("cx") != "48"

    page.fill("#mm", "350")
    for button, extension in [("save", "json"), ("export", "glb")]:
        with page.expect_download() as pending:
            page.click("#" + button)
        pending.value.save_as(folder / ("item." + extension))

    page.select_option("#preset", "Case")
    page.set_input_files("#source", folder / "item.json")
    assert page.locator("circle").nth(4).get_attribute("cx") != "48"
    assert page.input_value("#preset") == "Flask"


def fly(page):
    page.click("#aircraft")
    page.locator("#hangar canvas").wait_for()
    page.select_option("#stage", index=1)
    page.check("#flight")
    page.fill("#time", "1")
    page.uncheck("#flight")
    page.fill("#time", "0")
    page.select_option("#stage", index=3)
    page.click("#reset")
    page.screenshot(path="dist/kestrel.png")
    page.click("#play")
    page.wait_for_function("document.querySelector('#time').valueAsNumber > 0.1")
    page.click("#play")
    page.fill("#time", "3")
    page.locator("#hangar").screenshot(path="dist/bank.png")

    page.check("#edges")
    with page.expect_download() as pending:
        page.click("#flightExport")
    pending.value.save_as("dist/kestrel.glb")


def export_sequence(page):
    page.uncheck("#edges")
    page.check("#movie")
    page.fill("#time", "7")
    assert page.inner_text("#shot") == "Cockpit"
    page.fill("#time", "14")
    assert page.inner_text("#shot") == "Impact"
    page.locator("#hangar").screenshot(path="dist/impact.png")
    with page.expect_download() as pending:
        page.click("#flightExport")
    pending.value.save_as("dist/crosswind.glb")


def check_touchdown(scene):
    carrier = scene.objects["Citadel"]
    floor = scene.objects["Basin0"].matrix_world.translation.z
    hull = [obj for obj in carrier.children_recursive if obj.type == "MESH"]
    for frame in (340, 350, 360, 370, 380, 390, 408, 431):
        scene.frame_set(frame)
        bottom = min(
            (part.matrix_world @ vertex.co).z
            for part in hull
            for vertex in part.data.vertices
        )
        assert bottom >= floor, (frame, bottom, floor)
        if frame >= 350:
            assert bottom - floor < 0.02, (frame, bottom, floor)
    print("Touchdown clearance", round(bottom - floor, 4), "m")


def check_cinema(scene):
    from cinema import prepare

    cuts = prepare(scene)
    assert {143, 144, 191, 192, 263, 264} <= cuts
    assert (
        scene.camera.data.clip_end >= scene.objects["Suspended dust"].dimensions.length
    )
    for frame, visible in [(143, False), (144, True), (191, True), (192, False)]:
        scene.frame_set(frame, subframe=0.5)
        assert (scene.objects["Canopy"].scale.x > 0.99) == visible


def inspect_sequence():
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 0
    scene.frame_end = 431
    bpy.ops.import_scene.gltf(filepath=str(Path("dist/crosswind.glb").resolve()))
    scene.camera = next(obj for obj in scene.objects if obj.type == "CAMERA")
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720

    objects = scene.objects
    scene.frame_set(0)
    origin = scene.camera.matrix_world.translation.copy()
    scene.frame_set(168)
    assert (scene.camera.matrix_world.translation - origin).length > 100
    assert objects["Canopy"].scale.x > 0.99
    assert objects["Citadel"].matrix_world.translation.z > 20
    scene.frame_set(240)
    assert objects["Bolt4"].scale.x > 0.99
    assert objects["Canopy"].scale.x < 0.01
    check_touchdown(scene)

    bpy.ops.object.light_add(type="SUN", rotation=(0.7, -0.4, 0.5))
    bpy.context.object.data.energy = 3.6
    scene.world = bpy.data.worlds.new("Dawn")
    scene.world.color = (0.65, 0.45, 0.32)
    scene.frame_set(0)
    print("Crosswind", len(scene.objects), "nodes", scene.frame_end + 1, "frames")
    bpy.ops.wm.save_as_mainfile(filepath=str(Path("dist/crosswind.blend").resolve()))
    check_cinema(scene)


def inspect_aircraft():
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(Path("dist/kestrel.glb").resolve()))
    scene = bpy.context.scene
    textured = [image for image in bpy.data.images if image.size[0] == 512]
    assert textured and all(image.packed_file for image in textured)
    scene.frame_start = 0
    scene.frame_end = 8 * scene.render.fps - 1
    assert all(obj.data.polygons for obj in scene.objects if obj.type == "MESH")
    parts = [bpy.data.objects[name] for name in ("Sweep1", "Airframe", "Intake1")]
    scene.frame_set(0)
    initial = [part.matrix_local.copy() for part in parts]
    scene.frame_set(3 * scene.render.fps + 1)
    for part, start in zip(parts, initial):
        assert part.matrix_local != start, part.name

    scene.frame_set(0)
    print(len(scene.objects), "nodes", len(bpy.data.actions), "actions")
    bpy.ops.wm.save_as_mainfile(filepath=str(Path("dist/kestrel.blend").resolve()))


def compare(folder):
    import bpy
    from formero import import_form

    native = import_form(folder / "item.json")
    assert not native.data.validate()
    assert sum(len(face.vertices) == 4 for face in native.data.polygons) == 1856
    bpy.ops.import_scene.gltf(filepath=str(folder / "item.glb"))
    web = bpy.context.active_object
    assert native != web
    assert abs(native.dimensions.z - 0.35) < 1e-6
    for left, right in zip(native.dimensions, web.dimensions):
        assert abs(left - right) < 1e-6
    print(native.dimensions, web.dimensions)


with TemporaryDirectory() as directory:
    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=os.getenv("CHROME"),
            timeout=120000,
            args=["--enable-unsafe-swiftshader"],
        )
        page = browser.new_page(viewport={"width": 1440, "height": 880})
        exercise(page, Path(directory))
        fly(page)
        export_sequence(page)
        browser.close()
    compare(Path(directory))
    inspect_aircraft()
    inspect_sequence()
