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
