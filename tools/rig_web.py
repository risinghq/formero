"""Play the exported rigs in three.js and compare them with Blender.

Run `tools/rig.py` in Blender first, then `bun run rig`.
"""

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

RIGS = Path("dist/rig")
SITE = "http://rig.test/"
PAGE = '<body style="margin:0"><script type="module" src="view.js"></script>'
TOLERANCE = 0.001


def serve(route):
    """Answer from dist/rig, so the page needs no server."""
    name = route.request.url.removeprefix(SITE)
    if name:
        route.fulfill(path=RIGS / name)
    else:
        route.fulfill(body=PAGE, content_type="text/html")


def worst_error(expected, found):
    missing = expected.keys() - found.keys()
    assert not missing, f"The browser lost {sorted(missing)}"
    errors = {
        name: max(
            abs(there - here)
            for corner, other in zip(box, found[name], strict=True)
            for there, here in zip(corner, other, strict=True)
        )
        for name, box in expected.items()
    }
    return max(errors.items(), key=lambda entry: entry[1])


def compare(page, subject):
    places = json.loads((RIGS / f"{subject}.json").read_text())
    page.goto(SITE)
    page.wait_for_function("window.rig")
    clips = page.evaluate("url => rig.load(url)", f"{subject}.glb")
    assert clips, f"{subject}.glb has no animation"

    for second, expected in places.items():
        found = page.evaluate(
            "([second, names]) => rig.seek(second, names)",
            [float(second), list(expected)],
        )
        name, error = worst_error(expected, found)
        print(
            f"{subject} {float(second):.2f} s: {name} is off by {error * 1000:.2f} mm"
        )
        assert error < TOLERANCE, f"{subject}: {name} moved apart from Blender"
        page.screenshot(path=RIGS / f"{subject}-web-{float(second):.2f}.png")


def main():
    subjects = sorted(path.stem for path in RIGS.glob("*.glb"))
    assert subjects, "Export the rigs with tools/rig.py first"
    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=os.getenv("CHROME"),
            args=["--enable-unsafe-swiftshader"],
        )
        page = browser.new_page(viewport={"width": 1000, "height": 640})
        page.on("pageerror", lambda error: print(error))
        page.route(SITE + "**", serve)
        for subject in subjects:
            compare(page, subject)
        browser.close()


if __name__ == "__main__":
    main()
