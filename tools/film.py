"""Capture the web model at fixed time steps, independent of GPU speed."""

import argparse
import base64
import os
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright


def capture(page, stream, options):
    page.goto(Path("dist/index.html").resolve().as_uri() + "#aircraft", timeout=120000)
    page.locator("#hangar canvas").wait_for()
    seconds = 8 if options.flyby else page.evaluate("window.duration")
    for frame in range(0, seconds * 24, 12 if options.proof else 1):
        data = page.evaluate(
            "args => window.flightFrame(...args)",
            [frame / 24, not options.flyby, 480 if options.proof else 1280],
        )
        image = base64.b64decode(data.split(",")[1])
        if options.proof:
            Path(f"dist/proof-{frame:03}.jpg").write_bytes(image)
            continue
        if frame % 48 == 0:
            Path(f"dist/flight-{frame}.jpg").write_bytes(image)
            print(f"Captured frame {frame}")
        stream.write(image)


def record(browser, options):
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    if options.proof:
        capture(page, None, options)
        return
    command = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "image2pipe",
        "-framerate",
        "24",
        "-i",
        "-",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        "-crf",
        "17",
        "-movflags",
        "+faststart",
        "dist/kestrel.mp4" if options.flyby else "dist/crosswind.mp4",
    ]
    with (
        subprocess.Popen(command, stdin=subprocess.PIPE) as encoder,
        encoder.stdin as stream,
    ):
        capture(page, stream, options)
    if encoder.returncode:
        raise RuntimeError("Video encode failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--proof", action="store_true")
    parser.add_argument("--flyby", action="store_true")
    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=os.getenv("CHROME"),
            timeout=120000,
            args=["--enable-unsafe-swiftshader"],
        )
        record(browser, parser.parse_args())
        browser.close()
