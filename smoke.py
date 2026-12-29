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
    assert abs(native.dimensions.z - .35) < 1e-6
    for left, right in zip(native.dimensions, web.dimensions):
        assert abs(left - right) < 1e-6
    print(native.dimensions, web.dimensions)


with TemporaryDirectory() as directory:
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROME"),
                                         timeout=120000, args=["--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={'width': 1440, 'height': 880})
        exercise(page, Path(directory))
        fly(page)
        browser.close()
    compare(Path(directory))
    inspect_aircraft()
