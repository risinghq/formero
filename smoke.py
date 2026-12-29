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
        exercise(browser.new_page(), Path(directory))
        browser.close()
    compare(Path(directory))
