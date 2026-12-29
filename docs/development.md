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
