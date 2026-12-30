# Check and render

```sh
uv sync --locked
uv run --locked playwright install chromium
bun run lint
bun test
bun run smoke
bun run film
```

Set `CHROME` to an existing Chromium executable to skip the browser install.
Use `bun run format` to run Oxfmt and Ruff. [Tests](../tests/) cover geometry,
motion and baking. The [smoke check](../tools/smoke.py) operates the browser,
imports both GLBs into Blender and writes the editable scenes in `dist/`.
The sequence includes sand and a camera. The browser adds rocks, haze and
moving shadows. Use [formero.py](../tools/formero.py) in Blender's Text Editor
to import a saved profile as quads.

[Film capture](../tools/film.py) uses FFmpeg on PATH for a silent 720p MP4.
Use `bun run film --proof` to inspect frames at half-second intervals or
`bun run film --flyby` for the eight-second loop.

## Render in Blender

Run `bun run smoke` first to export the current animation. Then run
`bun run cinema 26 118 355 376` to save `dist/cinema.blend` and render
four frames in Cycles. The editable scene has 432 frames. Use the camera
view to check the descent between frames 300 and 383.

`bun run cinema --film` renders all nine shots to `dist/crosswind-cycles.mp4`.
`bun run cinema --impact` renders those 84 frames and encodes
`dist/impact.mp4` with FFmpeg. Preview renders default to half resolution
and eight samples. Use `--percent 100 --samples 16` for the saved scene's
quality settings.

The carrier lands on a level dry lake. Its lowest vertex sets the height
during the roll. Keep the landing area clear of rocks. The contact test
checks the footprint and the live and baked heights every half frame.

## Finish the hero shot

[hero.py](../tools/hero.py) builds a four-second pass of the Kestrel through a
canyon of scanned rock. It renders only the frames you name. Download the scans
once, then render:

```sh
python tools/shot/assets.py
blender -b --factory-startup --python tools/hero.py -- 54 66 --steps
```

Each frame leaves a multilayer EXR and a finished PNG in `dist/hero/`. The EXR
keeps the sun and the sky apart, with distance and object masks.
[comp.py](../tools/shot/comp.py) denoises each light, adds them, and applies
the layers of `STACK` in order. Every layer is one node group: mute it in
Blender to see the frame without it. `--steps` writes one still per layer.
`--finish` applies the layers again to frames you already rendered.

The film Kestrel is a denser aircraft than the web model, with the same outline
and joint names. [craft.py](../tools/shot/craft.py) describes each part as a
curved surface, and [surface.py](../tools/shot/surface.py) dresses it with
plates, rivets and machinery. [finishes.py](../tools/shot/finishes.py) paints
the wear.

[assets.py](../tools/shot/assets.py) lists the scans, which come from
[Poly Haven](https://polyhaven.com/license) under CC0. It checks each file
against the published checksum and stores it in `dist/assets/`.
