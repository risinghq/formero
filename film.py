"""Capture the web model at fixed time steps, independent of GPU speed."""

import base64
import os
from pathlib import Path
import subprocess

from playwright.sync_api import sync_playwright


def capture(page, stream):
    page.goto(Path("dist/index.html").resolve().as_uri() + "#aircraft", timeout=120000)
    page.locator("#hangar canvas").wait_for()
    for frame in range(192):
        data = page.evaluate("t => window.flightFrame(t)", frame / 24)
        image = base64.b64decode(data.split(",")[1])
        if frame % 48 == 0:
            Path(f"dist/flight-{frame}.jpg").write_bytes(image)
            print(f"Captured frame {frame}")
        stream.write(image)


def record(browser):
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    command = ["ffmpeg", "-loglevel", "error", "-y", "-f", "image2pipe",
               "-framerate", "24", "-i", "-", "-pix_fmt", "yuv420p",
               "-c:v", "libx264", "-crf", "17", "-movflags", "+faststart",
               "dist/kestrel.mp4"]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        with encoder.stdin as stream:
            capture(page, stream)
    if encoder.returncode:
        raise RuntimeError("Video encode failed")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROME"),
                                         timeout=120000, args=["--enable-unsafe-swiftshader"])
        record(browser)
        browser.close()
